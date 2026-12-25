use super::*;
pub fn validate(q:&Value) -> Result<()> {
    if q["v"]!=1 {return Err("Incompatible protocol".into());}
    if !matches!(q["op"].as_str(),Some("list"|"add"|"edit"|"remove"|"start"|"stop"|"install"|"key"|"refresh"|"update")) {
        return Err("Unsupported operation".into());
    }
    Ok(())
}
