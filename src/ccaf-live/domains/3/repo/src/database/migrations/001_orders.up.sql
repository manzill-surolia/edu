-- 001: books and orders. The way back is in 001_orders.down.sql.
CREATE TABLE books (
    isbn   text PRIMARY KEY,
    title  text NOT NULL,
    cents  integer NOT NULL CHECK (cents > 0),
    copies integer NOT NULL CHECK (copies >= 0)
);

CREATE TABLE orders (
    id     integer GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    isbn   text NOT NULL REFERENCES books (isbn),
    copies integer NOT NULL CHECK (copies > 0),
    cents  integer NOT NULL CHECK (cents > 0),
    status text NOT NULL CHECK (status IN ('new', 'paid', 'payment_unknown'))
);
