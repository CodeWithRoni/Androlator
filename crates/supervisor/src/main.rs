use rusqlite::{params, Connection};
use serde_json::{json, Value};
use std::{error::Error, io::{self, BufRead, Write}, path::PathBuf};
type Result<T> = std::result::Result<T, Box<dyn Error>>;

fn init(db: &Connection) -> Result<()> {
    db.execute_batch("CREATE TABLE IF NOT EXISTS profiles(
      id INTEGER PRIMARY KEY AUTOINCREMENT,
      name TEXT NOT NULL UNIQUE COLLATE NOCASE,
      kind TEXT NOT NULL CHECK(kind IN ('Phone','Tablet')),
      avd TEXT UNIQUE, cores INTEGER NOT NULL, ram INTEGER NOT NULL
    );")?;
    Ok(())
}

fn request(db: &Connection, q: &Value) -> Result<Value> {
    if q["v"] != 1 { return Err("Unsupported protocol".into()); }
    match q["op"].as_str() {
        Some("list") => (),
        Some("add") => {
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
            if avd.len()>128 || avd.starts_with('-') || !avd.bytes().all(|b| b.is_ascii_alphanumeric() || b"._-".contains(&b)) {
                return Err("Invalid Android device ID".into());
            }
            let n = db.execute("INSERT INTO profiles(name,kind,avd,cores,ram)
                VALUES(?1,?2,NULLIF(?3,''),?4,?5) ON CONFLICT DO NOTHING",
                params![name,kind,avd,cores,ram])?;
            if n == 0 { return Err("Name or Android device already in use".into()); }
        }
        Some("remove") => {
            let id = q["id"].as_i64().ok_or("Missing profile ID")?;
            if db.execute("DELETE FROM profiles WHERE id=?1", [id])? != 1 {
                return Err("Profile not found".into());
            }
        }
        _ => return Err("Unknown operation".into()),
    }
    let mut stmt = db.prepare("SELECT id,name,kind,COALESCE(avd,''),cores,ram FROM profiles ORDER BY id")?;
    let rows = stmt.query_map([], |r| Ok(json!({
        "uid": r.get::<_, i64>(0)?, "name": r.get::<_, String>(1)?,
        "kind": r.get::<_, String>(2)?, "avd": r.get::<_, String>(3)?,
        "cores": r.get::<_, i64>(4)?, "ram": r.get::<_, i64>(5)?
    })))?.collect::<rusqlite::Result<Vec<Value>>>()?;
    Ok(json!({"profiles":rows}))
}

fn main() -> Result<()> {
    let path = PathBuf::from(std::env::args_os().nth(1).ok_or("Database path required")?);
    let db = Connection::open(path)?;
    init(&db)?;
    for line in io::stdin().lock().lines() {
        let data = line?;
        let result: Result<Value> = match serde_json::from_str::<Value>(&data) {
            Ok(q) => request(&db, &q),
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
