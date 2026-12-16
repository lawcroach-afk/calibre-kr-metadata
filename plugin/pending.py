"""In-memory pending candidates, keyed by book_id. Nothing here is applied
until the user picks a candidate in the review dialog."""
_store = {}

def put(book_id, candidates):
    _store[book_id] = candidates

def get(book_id):
    return _store.get(book_id, [])

def all_pending():
    return dict(_store)

def clear(book_id):
    _store.pop(book_id, None)
