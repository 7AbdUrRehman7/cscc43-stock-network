CREATE TABLE Account (
    user_id   SERIAL PRIMARY KEY,
    username  VARCHAR(50)  NOT NULL UNIQUE,
    email     VARCHAR(255) NOT NULL UNIQUE,
    password  TEXT         NOT NULL
);
CREATE TABLE Stock (
    symbol        VARCHAR(10) PRIMARY KEY,
    company_name  VARCHAR(200) NOT NULL
);
CREATE TABLE DailyPrice (
    symbol  VARCHAR(10) NOT NULL REFERENCES Stock(symbol) ON DELETE CASCADE,
    date    DATE        NOT NULL,
    open    NUMERIC(12,4),
    high    NUMERIC(12,4),
    low     NUMERIC(12,4),
    close   NUMERIC(12,4) NOT NULL,
    volume  BIGINT,
    PRIMARY KEY (symbol, date)
);
CREATE TABLE Portfolio (
    portfolio_id  SERIAL PRIMARY KEY,
    name          VARCHAR(100) NOT NULL,
    cash_balance  NUMERIC(16,2) NOT NULL DEFAULT 0 CHECK (cash_balance >= 0),
    user_id       INT NOT NULL REFERENCES Account(user_id) ON DELETE CASCADE
);
CREATE TABLE Transaction (
    txn_id        SERIAL PRIMARY KEY,
    timestamp     TIMESTAMP NOT NULL DEFAULT now(),
    type          VARCHAR(10) NOT NULL CHECK (type IN ('deposit','withdraw','buy','sell')),
    amount        NUMERIC(16,2) NOT NULL CHECK (amount > 0),
    shares        INT CHECK (shares > 0),
    portfolio_id  INT NOT NULL REFERENCES Portfolio(portfolio_id) ON DELETE CASCADE,
    symbol        VARCHAR(10) REFERENCES Stock(symbol),
    CHECK ( (type IN ('buy','sell') AND symbol IS NOT NULL AND shares IS NOT NULL)
         OR (type IN ('deposit','withdraw') AND symbol IS NULL AND shares IS NULL) )
);
CREATE TABLE StockList (
    list_id    SERIAL PRIMARY KEY,
    name       VARCHAR(100) NOT NULL,
    is_public  BOOLEAN NOT NULL DEFAULT FALSE,
    user_id    INT NOT NULL REFERENCES Account(user_id) ON DELETE CASCADE
);
CREATE TABLE Holds (
    portfolio_id  INT NOT NULL REFERENCES Portfolio(portfolio_id) ON DELETE CASCADE,
    symbol        VARCHAR(10) NOT NULL REFERENCES Stock(symbol),
    shares        INT NOT NULL CHECK (shares > 0),
    PRIMARY KEY (portfolio_id, symbol)
);
CREATE TABLE Contains (
    list_id  INT NOT NULL REFERENCES StockList(list_id) ON DELETE CASCADE,
    symbol   VARCHAR(10) NOT NULL REFERENCES Stock(symbol),
    shares   INT NOT NULL CHECK (shares > 0),
    PRIMARY KEY (list_id, symbol)
);
CREATE TABLE SharedWith (
    list_id  INT NOT NULL REFERENCES StockList(list_id) ON DELETE CASCADE,
    user_id  INT NOT NULL REFERENCES Account(user_id) ON DELETE CASCADE,
    PRIMARY KEY (list_id, user_id)
);
CREATE TABLE Review (
    user_id     INT NOT NULL REFERENCES Account(user_id) ON DELETE CASCADE,
    list_id     INT NOT NULL REFERENCES StockList(list_id) ON DELETE CASCADE,
    text        VARCHAR(4000) NOT NULL,
    created_at  TIMESTAMP NOT NULL DEFAULT now(),
    edited_at   TIMESTAMP,
    PRIMARY KEY (user_id, list_id)
);
CREATE TABLE Friends (
    user_id1  INT NOT NULL REFERENCES Account(user_id) ON DELETE CASCADE,
    user_id2  INT NOT NULL REFERENCES Account(user_id) ON DELETE CASCADE,
    PRIMARY KEY (user_id1, user_id2),
    CHECK (user_id1 < user_id2)
);
CREATE TABLE FriendRequest (
    sender_id    INT NOT NULL REFERENCES Account(user_id) ON DELETE CASCADE,
    receiver_id  INT NOT NULL REFERENCES Account(user_id) ON DELETE CASCADE,
    status       VARCHAR(10) NOT NULL CHECK (status IN ('pending','accepted','rejected','removed')),
    updated_at   TIMESTAMP NOT NULL DEFAULT now(),
    PRIMARY KEY (sender_id, receiver_id),
    CHECK (sender_id <> receiver_id)
);
CREATE TABLE IF NOT EXISTS StockStatCache (
    symbol      VARCHAR(20) NOT NULL REFERENCES Stock(symbol) ON DELETE CASCADE,
    start_date  DATE NOT NULL,
    end_date    DATE NOT NULL,
    cov         DOUBLE PRECISION,
    beta        DOUBLE PRECISION,
    sample_days INT NOT NULL,
    computed_at TIMESTAMP NOT NULL DEFAULT now(),
    PRIMARY KEY (symbol, start_date, end_date)
);
CREATE TABLE IF NOT EXISTS StockPairStatCache (
    symbol_a    VARCHAR(20) NOT NULL REFERENCES Stock(symbol) ON DELETE CASCADE,
    symbol_b    VARCHAR(20) NOT NULL REFERENCES Stock(symbol) ON DELETE CASCADE,
    start_date  DATE NOT NULL,
    end_date    DATE NOT NULL,
    covariance  DOUBLE PRECISION,
    correlation DOUBLE PRECISION,
    sample_days INT NOT NULL,
    computed_at TIMESTAMP NOT NULL DEFAULT now(),
    PRIMARY KEY (symbol_a, symbol_b, start_date, end_date),
    CHECK (symbol_a <= symbol_b)
);
