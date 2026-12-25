use super::*;
pub fn params_for(network:&str,dns:&str)->Result<Vec<String>> {
    let (speed,delay)=match network {
        "Full"=>("full","none"), "LTE"=>("lte","lte"), "Edge"=>("edge","edge"),
        _=>return Err("Unsupported network".into())
    };
    let mut args=vec!["-netspeed".into(),speed.into(),"-netdelay".into(),delay.into()];
    if !dns.is_empty() {
        let addr=dns.parse::<std::net::Ipv4Addr>().map_err(|_|"Enter one IPv4 DNS address")?;
        args.extend(["-dns-server".into(),addr.to_string()]);
    }
    Ok(args)
}
