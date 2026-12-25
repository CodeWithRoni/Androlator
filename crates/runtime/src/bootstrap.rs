use super::*;
use sha2::{Digest,Sha256};
use std::io::{Read, Write, BufReader};

const INDEX:&str=include_str!(concat!(env!("OUT_DIR"),"/catalog.json"));
const IDS:[&str;3]=["emulator","platform-tools","system-images;android-33;default;x86_64"];
const HOST:&str="https://dl.google.com/android/repository/";

fn report(msg:&str){
    println!("{}",json!({"progress":msg}));
    let _=std::io::stdout().flush();
}
fn catalog()->Result<Value>{
    let c:Value=serde_json::from_str(INDEX)?;
    let packages=c["packages"].as_array().ok_or("No runtime catalog in this build")?;
    if packages.len()!=3 || c["terms"].as_str().unwrap_or("").trim().is_empty(){
        return Err("Invalid catalog".into())
    }
    for (p,id) in packages.iter().zip(IDS){
        let local=id=="emulator" && p["url"]=="bundled:engine.zip";
        if p["id"]!=id || (!local && !p["url"].as_str().unwrap_or("").starts_with(HOST))
            || p["size"].as_u64().unwrap_or_default()==0 || p["expanded"].as_u64().unwrap_or_default()==0{
            return Err("Invalid package entry".into())
        }
    }
    Ok(c)
}
pub fn info()->Value{
    match catalog(){
        Err(_)=>json!({}),
        Ok(c)=>{
            let packages=c["packages"].as_array().unwrap();
            let download:u64=packages.iter().filter(|p|p["url"]!="bundled:engine.zip").map(|p|p["size"].as_u64().unwrap()).sum();
            let disk:u64=packages.iter().map(|p|p["expanded"].as_u64().unwrap()).sum();
            json!({"embedded":packages[0]["url"]=="bundled:engine.zip","terms":c["terms"],"bytes":download,"disk":download+disk+6*1024*1024*1024u64,
                "revision":format!("{:x}",Sha256::digest(INDEX.as_bytes()))})
        }
    }
}
fn verify(file:&Path,p:&Value)->Result<()>{
    let f=fs::File::open(file)?;
    if Some(f.metadata()?.len())!=p["size"].as_u64(){return Err("Download length mismatch".into())}
    let mut read=BufReader::with_capacity(1024*1024,f);
    let mut hash=Sha256::new();
    let mut block=vec![0;1024*1024];
    loop{
        let n=read.read(&mut block)?;
        if n==0{break}
        hash.update(&block[..n]);
    }
    if p["sha256"]!=format!("{:x}",hash.finalize()){return Err("Package checksum failed".into())}
    Ok(())
}
fn unpack(file:&Path,base:&Path,folder:&str,expected:u64)->Result<()>{
    let mut archive=zip::ZipArchive::new(BufReader::new(fs::File::open(file)?))?;
    let mut total=0u64;
    for i in 0..archive.len(){
        let mut entry=archive.by_index(i)?;
        if entry.name().contains(['\\',':']) || entry.name().split('/').any(|v|v=="..")
            || entry.unix_mode().is_some_and(|m|m&0o170000==0o120000){return Err("Unsafe ZIP entry".into())}
        let path=entry.enclosed_name().ok_or("Invalid ZIP member")?;
        if !path.starts_with(folder){return Err("Unexpected package layout".into())}
        let target=base.join(path);
        if entry.is_dir(){fs::create_dir_all(&target)?;continue;}
        total=total.checked_add(entry.size()).ok_or("Overflow")?;
        if total>expected{return Err("Expanded package too large".into())}
        fs::create_dir_all(target.parent().unwrap())?;
        let mut out=fs::OpenOptions::new().create_new(true).write(true).open(target)?;
        let limit=entry.size();
        if std::io::copy(&mut entry.by_ref().take(limit+1),&mut out)?!=limit{return Err("Truncated package".into())}
    }
    if total!=expected{return Err("Incomplete package".into())}
    Ok(())
}
pub fn setup(dest:&Path,revision:&str,cache:Option<&Path>)->Result<()>{
    let c=catalog()?;
    if info()["revision"]!=revision{return Err("Review current runtime terms first".into())}
    if dest.exists(){return Err("Existing private runtime was left unchanged".into())}
    let parent=dest.parent().ok_or("Missing application data path")?;
    let staging=tempfile::Builder::new().prefix("android-staging-").tempdir_in(parent)?;
    let root=staging.path().join("runtime");
    fs::create_dir(&root)?;
    for (i,p) in c["packages"].as_array().unwrap().iter().enumerate(){
        let url=p["url"].as_str().unwrap();
        let folder=IDS[i].split(';').next_back().unwrap();
        let archive=if url=="bundled:engine.zip"{
            std::env::current_exe()?.with_file_name("engine.zip")
        }else if let Some(source)=cache{
            source.join(url.rsplit('/').next().unwrap())
        }else{
            let archive=staging.path().join(format!("{i}.zip"));
            report(&format!("Downloading {} of 3: {folder}",i+1));
            let curl=PathBuf::from(std::env::var_os("SystemRoot").ok_or("Windows required")?).join("System32/curl.exe");
            let status=tool(&curl).args(["-q","--fail","--location","--proto","=https","--proto-redir","=https",
                "--connect-timeout","20","--speed-limit","1024","--speed-time","120","--retry","2",
                "--max-filesize",&p["size"].to_string(),"--output"]).arg(&archive).arg(url).status()?;
            if !status.success(){return Err("Download failed. Check connectivity and available disk space.".into())}
            archive
        };
        report(&format!("Verifying and extracting {folder}"));
        verify(&archive,p)?;
        let output=if i==2{root.join("system-images/android-33/default")}else{root.clone()};
        unpack(&archive,&output,folder,p["expanded"].as_u64().unwrap())?;
    }
    if !custom::image_ready(&root) || !root.join("emulator/emulator.exe").is_file() || !root.join("platform-tools/adb.exe").is_file(){
        return Err("Runtime components missing".into())
    }
    fs::write(root.join("release.json"),INDEX)?;
    fs::rename(root,dest)?;
    Ok(())
}
#[cfg(test)]
mod tests{
    use super::*;
    #[test]
    fn reject_bad_size_and_checksum(){
        let temp=tempfile::tempdir().unwrap();
        let file=temp.path().join("test");
        fs::write(&file,b"abc").unwrap();
        assert!(verify(&file,&json!({"size":3,"sha256":"bad"})).is_err());
        assert!(verify(&file,&json!({"size":2})).is_err());
    }
}
