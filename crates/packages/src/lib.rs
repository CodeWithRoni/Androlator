use super::*;
pub fn apk(file:&str)->Result<PathBuf>{
    let p=Path::new(file);
    if !p.is_absolute() || !p.is_file() || !p.extension().is_some_and(|s| s.eq_ignore_ascii_case("apk")) {
        return Err("Select an existing .apk file".into());
    }
    Ok(p.canonicalize()?)
}
