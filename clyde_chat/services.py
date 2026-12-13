from clyde_chat.config import DATA_DIR
from clyde_chat.runner import ChatRunner
from clyde_chat.store import SessionStore

STORE = SessionStore(DATA_DIR)
RUNNER = ChatRunner(STORE)
