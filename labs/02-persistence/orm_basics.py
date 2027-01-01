from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, Session
from sqlalchemy import create_engine

class Base(DeclarativeBase):
    pass

# Declare what the structure of a book inside the DB should be
class Book(Base):
    __tablename__ = 'books'

    book_id: Mapped[int] = mapped_column(primary_key=True)
    title: Mapped[str] = mapped_column()
    author: Mapped[str] = mapped_column()
    year: Mapped[int] = mapped_column()
    price: Mapped[float] = mapped_column()
    isbn: Mapped[str | None] = mapped_column()

engine = create_engine('postgresql+psycopg://postgres:bbh-dev@localhost:5432/postgres', echo=True)

# Borrow a connection from the engine using Session
with Session(engine) as session:
    book_1 = session.get(Book, 1)

    # Check if the book is None or not before retrieving data
    if book_1 is not None:
        print(book_1.title)
