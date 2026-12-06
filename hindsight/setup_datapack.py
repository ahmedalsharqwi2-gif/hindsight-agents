"""Upload the handbook (16 policy docs + 20 synthetic distractors) to the Meko datapack knowledge base."""
from .meko import Meko
from .scenario import HANDBOOK, load_distractors

m = Meko()
m.connect()
docs = {**HANDBOOK, **load_distractors()}
for name, text in docs.items():
    d = m.upload_knowledge(name, text.encode(), "text/markdown")
    st = m.wait_indexed(d.get("status_url") or d.get("_status_url"))
    print(name, st.get("state"), flush=True)
