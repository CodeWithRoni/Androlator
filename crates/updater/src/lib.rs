use super::*;
use std::{process::{Command,Stdio},path::Path};
#[cfg(windows)]use std::os::windows::process::CommandExt;

fn version(tag:&str)->Result<[u32;3]>{
    let s=tag.strip_prefix('v').unwrap_or(tag);
    let parts=s.split('.').map(str::parse::<u32>).collect::<std::result::Result<Vec<_>,_>>()?;
    Ok(parts.try_into().map_err(|_|"Expected a stable x.y.z version")?)
}

pub fn check(folder:&Path,install:bool)->Result<Value>{
    let system=PathBuf::from(std::env::var_os("SystemRoot").ok_or("Windows required")?).join("System32");
    let curl=|url:&str|{
        let mut cmd=Command::new(system.join("curl.exe"));
        #[cfg(windows)] cmd.creation_flags(0x08000000);
        cmd.args(["-q","--fail","--silent","--proto","=https","--proto-redir","=https","--location",
                  "--connect-timeout","5","--max-time",if install{"100"}else{"12"},url]);
        cmd.stdin(Stdio::null()).stderr(Stdio::null());
        cmd
    };
    let res=curl("https://api.github.com/repos/CodeWithRoni/Androlator/releases/latest").output()?;
    if !res.status.success(){return Err("No published release or GitHub unavailable".into())}
    let data:Value=serde_json::from_slice(&res.stdout)?;
    let tag=data["tag_name"].as_str().ok_or("Missing version")?;
    let next=version(tag)?;
    if next<=version(env!("CARGO_PKG_VERSION"))?{return Ok(json!({"update":"Already up to date"}))}
    let signer=option_env!("ANDROLATOR_SIGNER_SHA256").unwrap_or("");
    let trusted=signer.len()==64 && signer.bytes().all(|c|c.is_ascii_hexdigit());
    if !install{
        return Ok(json!({"update":if trusted{format!("Version {tag} available")}else{format!("Version {tag} available. Automatic install disabled: publisher not configured.")},"canInstall":trusted}));
    }
    if !trusted{return Err("No trusted publisher configured".into());}
    let asset=data["assets"].as_array().and_then(|a|a.iter().find(|x|x["name"]=="Androlator-Setup-x64.exe")).ok_or("Installer not published")?;
    let digest=asset["digest"].as_str().and_then(|d|d.strip_prefix("sha256:")).ok_or("Missing release digest")?;
    if digest.len()!=64 || !digest.bytes().all(|b|b.is_ascii_hexdigit()){return Err("Invalid digest".into())}
    let url=format!("https://github.com/CodeWithRoni/Androlator/releases/download/{tag}/Androlator-Setup-x64.exe");
    if asset["browser_download_url"]!=url.as_str(){return Err("Unexpected release URL".into());}
    std::fs::create_dir_all(folder)?;
    let file=folder.join(format!("setup-{}.exe",std::process::id()));
    if !curl(&url).args(["--max-filesize","268435456","--output"]).arg(&file).status()?.success(){return Err("Download failed".into())}
    let mut verify=Command::new(system.join("WindowsPowerShell/v1.0/powershell.exe"));
    #[cfg(windows)] verify.creation_flags(0x08000000);
    let result=verify.env("SETUP_PATH",&file).env("SIGNER_PIN",signer).env("FILE_PIN",digest)
        .args(["-NoProfile","-NonInteractive","-Command",r#"
        $ErrorActionPreference='Stop'
        $file=$env:SETUP_PATH
        $lock=[System.IO.File]::Open($file,'Open','Read','Read')
        try {
          if ((Get-FileHash -LiteralPath $file -Algorithm SHA256).Hash -ne $env:FILE_PIN) {exit 2}
          $signature=Get-AuthenticodeSignature -LiteralPath $file
          if ($signature.Status -ne 'Valid') {exit 3}
          $hash=[Security.Cryptography.SHA256]::Create().ComputeHash($signature.SignerCertificate.RawData)
          if ([BitConverter]::ToString($hash).Replace('-','') -ne $env:SIGNER_PIN) {exit 4}
          Start-Process -FilePath $file
        } finally { $lock.Dispose() }
        "#]).stdout(Stdio::null()).stderr(Stdio::null()).status()?;
    if !result.success(){return Err("Installer authenticity check failed".into())}
    Ok(json!({"update":"Verified setup opened. Close Androlator to finish."}))
}
#[cfg(test)]
mod tests{
    use super::*;
    #[test] fn version_policy(){
        assert!(version("v0.10.1").unwrap()>version("0.2.0").unwrap());
        assert!(version("v2.0.0-beta").is_err());
        assert!(version("../2").is_err());
    }
}
