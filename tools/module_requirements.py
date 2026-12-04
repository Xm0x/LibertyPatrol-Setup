"""Official modules and the modules each one needs. Optional peers are not listed."""

REQUIRES = {
    'lp.cevls': set(), 'lp.driving': set(), 'lp.patrol': set(), 'lp.records': set(),
    'lp.encounters': {'lp.patrol', 'lp.records'},
    'lp.progression': {'lp.patrol', 'lp.records'},
    'lp.mdt': {'lp.patrol', 'lp.records'},
    'lp.radar': {'lp.patrol', 'lp.records'},
    'lp.dispatch': {'lp.patrol', 'lp.records', 'lp.encounters', 'lp.driving'},
    'lp.services': {'lp.patrol', 'lp.records', 'lp.encounters', 'lp.dispatch'},
    'lp.callouts': {'lp.patrol', 'lp.records', 'lp.encounters', 'lp.dispatch'},
}
