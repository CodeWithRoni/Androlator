use super::*;
use std::{collections::HashMap,fs,net::TcpListener,path::Path,process::{Command,Stdio,Child},time::{Instant,Duration},thread,sync::{Arc,Mutex,mpsc}};
#[cfg(windows)] use std::os::windows::process::CommandExt;
pub mod network;
pub mod bootstrap;
mod custom;
#[path="../../packages/src/lib.rs"] mod packages;

fn tool(exe:&Path)->Command{
    let mut cmd=Command::new(exe);
    cmd.stdin(Stdio::null()).stderr(Stdio::null()).stdout(Stdio::null());
    #[cfg(windows)] cmd.creation_flags(0x08000000);
    cmd
}
fn output(cmd:&mut Command,secs:u64)->Result<String>{
    let mut child=cmd.stdout(Stdio::piped()).spawn()?;
    let start=Instant::now();
    while child.try_wait()?.is_none(){
        if start.elapsed()>Duration::from_secs(secs){
            let _=child.kill(); let _=child.wait(); return Err("Android tool timed out".into())
        }
        thread::sleep(Duration::from_millis(50));
    }
    let out=child.wait_with_output()?;
    if !out.status.success(){return Err("Android command failed".into());}
    Ok(String::from_utf8_lossy(&out.stdout).trim().to_string())
}
const EMU:&str=if cfg!(windows){"emulator/emulator.exe"}else{"emulator/emulator"};
const ADB:&str=if cfg!(windows){"platform-tools/adb.exe"}else{"platform-tools/adb"};
fn sdk(home:&Path)->Option<PathBuf>{
    let mut roots=Vec::new();
    if let Ok(p)=std::env::current_exe(){roots.push(p.parent()?.join("runtime"));}
    roots.push(home.with_file_name("android-33"));
    for key in ["ANDROLATOR_RUNTIME","ANDROID_HOME","ANDROID_SDK_ROOT","LOCALAPPDATA"]{
        if let Some(v)=std::env::var_os(key){
            let mut p=PathBuf::from(v);
            if key=="LOCALAPPDATA"{p.push("Android/Sdk");}
            roots.push(p);
        }
    }
    roots.into_iter().find(|p|p.is_absolute() && p.join(EMU).is_file() && p.join(ADB).is_file())
}
#[derive(Default,Clone)]
struct Status{state:String,detail:String}
struct Session{port:u16,status:Arc<Mutex<Status>>,tx:mpsc::SyncSender<Action>,thread:thread::JoinHandle<()>}
enum Action{Stop,Key(u32),Install(PathBuf)}
pub struct Manager{
    root:Option<PathBuf>, home:PathBuf, sessions:HashMap<i64,Session>, pub devices:Vec<String>, pub managed:bool
}
impl Manager{
    pub fn new(home:PathBuf,smoke:bool)->Self{
        let mut m=Self{root:None,home,sessions:HashMap::new(),devices:vec![],managed:false};
        if !smoke{m.refresh();}
        m
    }
    pub fn refresh(&mut self){
        self.root=sdk(&self.home);
        self.devices.clear();
        self.managed=false;
        if let Some(root)=&self.root{
            self.managed=custom::image_ready(root);
            let mut cmd=tool(&root.join(EMU));
            let lines=output(cmd.arg("-list-avds"),10).unwrap_or_default();
            self.devices=lines.lines().map(str::trim).filter(|n|valid_avd(n)).map(str::to_string).collect();
        }
    }
    pub fn busy(&self)->bool {self.sessions.values().any(|s|!s.thread.is_finished())}
    pub fn active(&self,id:i64)->bool{self.sessions.get(&id).is_some_and(|s|!s.thread.is_finished())}
    pub fn decorate(&self,row:&mut Value){
        let id=row["uid"].as_i64().unwrap();
        let avd=row["avd"].as_str().unwrap();
        let available=if avd=="@managed"{self.managed}else{self.devices.iter().any(|x|x==avd)};
        row["available"]=json!(available);
        row["active"]=json!(self.active(id));
        if let Some(s)=self.sessions.get(&id){
            let status=s.status.lock().unwrap();
            row["state"]=json!(status.state);
            row["detail"]=json!(status.detail);
        }else{row["state"]=json!(if available{"Stopped"}else{"Setup needed"});}
    }
    pub fn forget(&mut self,id:i64){self.sessions.remove(&id);}
    pub fn action(&mut self,row:&Value,q:&Value)->Result<()>{
        let id=row["uid"].as_i64().ok_or("No profile")?;
        if q["op"]!="start"{
            let s=self.sessions.get(&id).ok_or("No session")?;
            let action=match q["op"].as_str(){
                Some("stop")=>Action::Stop,
                Some("install")=>Action::Install(packages::apk(q["file"].as_str().unwrap_or(""))?),
                Some("key")=>{let code=q["code"].as_u64().ok_or("Missing key")?;
                    if !matches!(code,3|4|19..=25|66|187){return Err("Unsupported key".into())}
                    Action::Key(code as u32)},
                _=>return Err("Unknown session action".into())
            };
            s.tx.try_send(action).map_err(|_|"Device busy or closed")?;
            return Ok(());
        }
        if self.active(id){return Err("Already running".into())}
        let root=self.root.as_ref().ok_or("No Android runtime found")?.clone();
        let port=(5554u16..5682).step_by(2).find(|p|{
            !self.sessions.values().any(|s|s.port==*p && !s.thread.is_finished()) &&
            TcpListener::bind(("127.0.0.1",*p)).is_ok() && TcpListener::bind(("127.0.0.1",*p+1)).is_ok()
        }).ok_or("No free emulator ports")?;
        let mut cmd=tool(&root.join(EMU));
        let avd=row["avd"].as_str().ok_or("Missing device")?;
        let name=if avd=="@managed" && self.managed{
            cmd.env("ANDROID_AVD_HOME",&self.home).env("ANDROID_HOME",&root).env("ANDROID_SDK_ROOT",&root);
            let managed=custom::prepare(&self.home,id,row["kind"]=="Tablet")?;
            let dir=self.home.join(format!("{managed}.avd"));
            cmd.arg("-datadir").arg(&dir).arg("-data").arg(dir.join("userdata-qemu.img"));
            managed
        }else if self.devices.iter().any(|d|d==avd){avd.to_string()}else{return Err("Device unavailable".into())};
        let args=launch_args(row,port,&name)?;
        fs::create_dir_all(&self.home)?;
        let log=fs::OpenOptions::new().create(true).append(true).open(self.home.join(format!("{id}.log")))?;
        #[cfg(not(windows))] cmd.args(["-no-window","-no-audio","-no-snapshot","-no-boot-anim"]);
        cmd.args(args).stdout(log.try_clone()?).stderr(log);
        let child=cmd.spawn()?;
        let status=Arc::new(Mutex::new(Status{state:"Booting".into(),detail:String::new()}));
        let view=status.clone();
        let (tx,rx)=mpsc::sync_channel(12);
        let handle=thread::spawn(move||watch(child,root,port,name,view,rx));
        self.sessions.insert(id,Session{port,status,tx,thread:handle});
        Ok(())
    }
}
fn launch_args(row:&Value,port:u16,name:&str)->Result<Vec<String>>{
    let gpu=row["renderer"].as_str().unwrap_or("auto");
    if !valid_avd(name)||!matches!(gpu,"auto"|"host"|"software"|"swiftshader"|"swangle"){return Err("Invalid runtime settings".into());}
    let mut args=vec!["-avd".to_owned(),name.into(),"-port".into(),port.to_string(),
        "-cores".into(),row["cores"].to_string(),"-memory".into(),(row["ram"].as_i64().ok_or("Missing RAM")?*1024).to_string(),
        "-gpu".into(),gpu.into(),"-accel".into(),"on".into()];
    if row["cold"]==true{args.push("-no-snapshot-load".into());}
    args.extend(network::params_for(row["network"].as_str().unwrap_or("Full"),row["dns"].as_str().unwrap_or(""))?);
    Ok(args)
}
fn watch(mut child:Child,root:PathBuf,port:u16,name:String,status:Arc<Mutex<Status>>,rx:mpsc::Receiver<Action>){
    let serial=format!("emulator-{port}");
    let adb=||{let mut cmd=tool(&root.join(ADB));cmd.args(["-s",&serial]);cmd};
    let owns=||output(adb().args(["emu","avd","name"]),3).is_ok_and(|s|s.lines().next()==Some(name.as_str()));
    let report=|state:&str,detail:&str|{*status.lock().unwrap()=Status{state:state.into(),detail:detail.into()};};
    let started=Instant::now();
    let mut ready=false;
    loop{
        match child.try_wait(){
            Ok(Some(code))=>{if code.success(){report("Stopped","")}else{report("Failed","Emulator exited. Check the instance log.")}return}
            Err(_)=>{report("Failed","Cannot inspect emulator process");return}
            _=>{}
        }
        if !ready && started.elapsed().as_secs()>=300{
            let _=child.kill(); let _=child.wait();report("Failed","Boot timeout. Try cold boot.");return
        }
        match rx.recv_timeout(Duration::from_millis(if ready{350}else{1300})){
            Ok(Action::Stop)|Err(mpsc::RecvTimeoutError::Disconnected)=>{
                report("Stopping","");
                if owns(){
                    if ready {let _=output(adb().args(["shell","sync"]),15);}
                    let _=output(adb().args(["emu","kill"]),8);
                }
                for _ in 0..200{
                    if matches!(child.try_wait(),Ok(Some(_))){break;}
                    thread::sleep(Duration::from_millis(100));
                }
                let _=child.kill();let _=child.wait();report("Stopped","");return
            }
            Ok(action) if ready && owns()=>{
                match action{
                    Action::Install(path)=>{
                        report("Installing","");
                        let ok=output(adb().args(["install","--no-incremental"]).arg(path),120).is_ok_and(|s|s.contains("Success"));
                        report("Running",if ok{"APK installed"}else{"Installation failed"});
                    }
                    Action::Key(key)=>{let _=output(adb().args(["shell","input","keyevent",&key.to_string()]),4);}
                    _=>{}
                }
            }
            Err(mpsc::RecvTimeoutError::Timeout) if !ready=>{
                if owns() && output(adb().args(["shell","getprop","sys.boot_completed"]),4).as_deref().ok()==Some("1")
                    && output(adb().args(["shell","pm","path","android"]),4).is_ok_and(|s|s.starts_with("package:")){
                    ready=true;report("Running","");
                }
            }
            _=>{}
        }
    }
}
#[cfg(test)]
mod tests{
    use super::*;
    #[test] fn args_and_network(){
        let row=json!({"ram":2,"cores":2,"cold":true,"dns":"1.1.1.1"});
        let args=launch_args(&row,5554,"Work").unwrap();
        assert!(args.contains(&"2048".into()) && args.contains(&"-no-snapshot-load".into()));
        assert!(network::params_for("Full","bad address").is_err());
        assert!(launch_args(&row,5554,"../Work").is_err());
    }
}
