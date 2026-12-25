function filtered(rows, group, query) {
    const key = query.trim().toLowerCase()
    return rows.filter(function(r) {
        return (!group || r.kind === group) &&
            (r.name + " " + r.avd).toLowerCase().includes(key)
    })
}
function history(values, value) {
    return values.concat([Math.max(0, Math.min(100, value))]).slice(-48)
}
function config(name, kind, avd, cores, ram) {
    return {op:"add", name:name.trim(), kind:kind, avd:avd, cores:cores, ram:ram}
}
