"""uvicorn の起動用: uvicorn stem_tab.interfaces.api.main:app --reload"""

from stem_tab.interfaces.api.app import create_app

app = create_app()
