"""The toolbelt's solvers run in a serve worker, with their JSON-lines log off: the log is for scripts in the
task container, and the harness folder is read-only here."""


def route_many(**args) -> dict:
    from toolbelt.ple_solvers import common, routing

    common.quiet = True
    return routing.route_many(**args)
