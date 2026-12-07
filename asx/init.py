import sys
from pathlib import Path
from . import config, db

def init(project_name, description, retroactive=False):
    for d in ("skills", "workflows"): (config.ROOT / d).mkdir(exist_ok=True)
    config.write_default_config(); db.init_db()
    db.set_state("project", {"name": project_name, "description": description})
    if retroactive:
        mds = [str(p.relative_to(config.ROOT)) for p in config.ROOT.rglob("*.md")
               if ".as" not in p.parts and "skills" not in p.parts]
        db.log_decision("init", f"retroactive scan: {len(mds)} md files", {"files": mds})
    db.log_decision("init", f"initialised project '{project_name}'")

if __name__ == "__main__":
    init(sys.argv[1] if len(sys.argv) > 1 else "project", sys.argv[2] if len(sys.argv) > 2 else "",
         "--retroactive" in sys.argv)
