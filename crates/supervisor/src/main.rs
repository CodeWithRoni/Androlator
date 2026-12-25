use rusqlite::{params, Connection};
use serde_json::{json, Value};
use std::{error::Error, io::{self, BufRead, Write}, path::PathBuf};
type Result<T> = std::result::Result<T, Box<dyn Error>>;


#[path="../../runtime/src/lib.rs"] mod runtime;
#[path="../../protocol/src/lib.rs"] mod protocol;
#[path="../../updater/src/lib.rs"] mod updater;
fn init(db:&Connection)->Result<()>{
    db.execute_batch(include_str!("../../storage/migrations/001.sql"))?;
    Ok(())
}
fn valid_avd(s:&str)->bool{
    !s.is_empty() && s.len()<=128 && !s.starts_with('-') && !s.starts_with('.') &&
    s.bytes().all(|b|b.is_ascii_alphanumeric()||b"._-".contains(&b))
}
fn request(db:&Connection,q:&Value)->Result<Value>{
    protocol::validate(q)?;
    let tx=db.unchecked_transaction()?;
    match q["op"].as_str(){
        Some("list")=>(),
        Some("add"|"edit")=>{
            let name = q["name"].as_str().unwrap_or("").trim();
            let kind = q["kind"].as_str().unwrap_or("");
            let avd = q["avd"].as_str().unwrap_or("");
            let cores = q["cores"].as_i64().unwrap_or(0);
            let ram = q["ram"].as_i64().unwrap_or(0);
            if name.is_empty() || name.chars().count() > 48 || name.chars().any(char::is_control) {
                return Err("Use a name of 1–48 characters".into());
            }
            if !matches!(kind, "Phone" | "Tablet") || !(1..=8).contains(&cores) || !(1..=16).contains(&ram) {
                return Err("Invalid device configuration".into());
            }

            if !avd.is_empty() && avd!="@managed" && !valid_avd(avd){return Err("Invalid device name".into())}
            let gpu=q["renderer"].as_str().unwrap_or("auto");
            if !matches!(gpu,"auto"|"host"|"software"|"swiftshader"|"swangle"){return Err("Invalid renderer".into())}
            let net=q["network"].as_str().unwrap_or("Full");
            let dns=q["dns"].as_str().unwrap_or("");
            runtime::network::params_for(net,dns)?;
            let cold=q["cold"].as_bool().unwrap_or(false);
            let target=if avd=="@managed"{""}else{avd};
            let id=if q["op"]=="edit"{
                let id=q["id"].as_i64().ok_or("Missing profile")?;
                if tx.execute("UPDATE profiles SET name=?1,kind=?2,avd=NULLIF(?3,''),cores=?4,ram=?5 WHERE id=?6",
                    params![name,kind,target,cores,ram,id])?!=1{return Err("Missing profile".into())}
                id
            }else{
                tx.execute("INSERT INTO profiles(name,kind,avd,cores,ram) VALUES(?1,?2,NULLIF(?3,''),?4,?5)",
                    params![name,kind,target,cores,ram])?;
                tx.last_insert_rowid()
            };
            if avd=="@managed"{
                tx.execute("UPDATE profiles SET avd=?1 WHERE id=?2",params![format!("@managed:{id}"),id])?;
            }
            tx.execute("INSERT OR REPLACE INTO options(profile,renderer,network,dns,cold) VALUES(?1,?2,?3,?4,?5)",params![id,gpu,net,dns,cold])?;
        }
        Some("remove") => {
            let id = q["id"].as_i64().ok_or("Missing profile ID")?;
            if tx.execute("DELETE FROM profiles WHERE id=?1", [id])? != 1 {
                return Err("Profile not found".into());
            }
        }
        _ => return Err("Unknown operation".into()),
    }

    tx.commit()?;
    let mut stmt=db.prepare("SELECT id,name,kind,CASE WHEN avd LIKE '@managed:%' THEN '@managed' ELSE COALESCE(avd,'') END,cores,ram,
       COALESCE(renderer,'auto'),COALESCE(network,'Full'),COALESCE(dns,''),COALESCE(cold,0)
       FROM profiles LEFT JOIN options ON profile=id ORDER BY id")?;
    let rows = stmt.query_map([], |r| Ok(json!({
        "uid": r.get::<_, i64>(0)?, "name": r.get::<_, String>(1)?,
        "kind": r.get::<_, String>(2)?, "avd": r.get::<_, String>(3)?,
        "cores": r.get::<_, i64>(4)?, "ram": r.get::<_, i64>(5)?, "renderer":r.get::<_,String>(6)?, "network":r.get::<_,String>(7)?,
        "dns":r.get::<_,String>(8)?, "cold":r.get::<_,bool>(9)?
    })))?.collect::<rusqlite::Result<Vec<Value>>>()?;
    Ok(json!({"profiles":rows}))
}


fn dispatch(db:&Connection,m:&mut runtime::Manager,q:&Value)->Result<Value>{
    protocol::validate(q)?;
    let op=q["op"].as_str().unwrap();
    let id=q["id"].as_i64().unwrap_or(-1);
    if matches!(op,"edit"|"remove") && m.active(id){return Err("Stop the device first".into());}
    if op=="refresh"{m.refresh();}
    let mut data=if matches!(op,"add"|"edit"|"remove"|"list"){
        request(db,q)?
    }else{request(db,&json!({"v":1,"op":"list"}))?};
    if matches!(op,"edit"|"remove"){m.forget(id);}
    let rows=data["profiles"].as_array_mut().unwrap();
    if matches!(op,"start"|"stop"|"install"|"key"){
        let row=rows.iter().find(|r|r["uid"]==id).ok_or("Profile missing")?;
        m.action(row,q)?;
    }
    for row in rows{m.decorate(row);}
    data["devices"]=json!(m.devices);
    data["managed"]=json!(m.managed);
    if q["catalog"]==true && !m.managed {data["catalog"]=runtime::bootstrap::info();}
    data["op"]=q["op"].clone();
    Ok(data)
}
fn main() -> Result<()> {
    let path = PathBuf::from(std::env::args_os().nth(1).ok_or("Database path required")?);
    let smoke=path==std::path::Path::new(":memory:");
    let path=if smoke || path.is_absolute(){path}else{std::env::current_dir()?.join(path)};
    let private=path.with_file_name("android-33");
    if let Some(cache)=std::env::args_os().nth(2) {
        if std::env::var("GITHUB_ACTIONS").as_deref()!=Ok("true"){return Err("CI verification only".into())}
        let details=runtime::bootstrap::info();
        runtime::bootstrap::setup(&private,details["revision"].as_str().ok_or("Missing catalog")?,Some(std::path::Path::new(&cache)))?;
        return Ok(())
    }
    let mut manager=runtime::Manager::new(path.with_file_name("instances"),smoke);
    let db = Connection::open(&path)?;
    init(&db)?;
    for line in io::stdin().lock().lines() {
        let data = line?;
        let result: Result<Value> = match serde_json::from_str::<Value>(&data) {
            Ok(q) if q["op"]=="provision" && q["v"]==1 && !smoke=>{
                if manager.busy() || manager.managed{Err("Stop running phones or use the existing runtime".into())}
                else{runtime::bootstrap::setup(&private,q["accepted"].as_str().unwrap_or(""),None)
                    .and_then(|_|dispatch(&db,&mut manager,&json!({"v":1,"op":"refresh"})))}
            }
            Ok(q) if q["op"]=="update" && q["v"]==1 && !smoke => {
                if manager.busy(){Err("Stop devices before checking for updates".into())}
                else{updater::check(&path.with_file_name("updates"),q["install"]==true)}
            }
            Ok(q) => dispatch(&db,&mut manager,&q),
            Err(e) => Err(e.into()),
        };
        println!("{}", result.unwrap_or_else(|e| json!({"error": e.to_string()})));
        io::stdout().flush()?;
    }
    Ok(())
}

#[cfg(test)]
mod tests {
    use super::*;
    #[test]
    fn lifecycle() -> Result<()> {
        let db = Connection::open_in_memory()?;
        init(&db)?;
        let mut q = json!({"v":1,"op":"add","name":"ফোন","kind":"Phone","ram":2,"cores":2,"avd":"Pixel_8"});
        let rows = request(&db,&q)?;
        assert_eq!(rows["profiles"][0]["name"],"ফোন");
        assert!(request(&db,&q).is_err());
        q["name"]=json!("Second");
        assert!(request(&db,&q).is_err());
        q["avd"]=json!("");
        q["cores"]=json!(0);
        assert!(request(&db,&q).is_err());
        assert!(request(&db,&json!({"v":2,"op":"list"})).is_err());
        assert_eq!(request(&db,&json!({"v":1,"op":"remove","id":1}))?["profiles"],json!([]));
        Ok(())
    }
}
