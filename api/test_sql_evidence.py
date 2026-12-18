import unittest

from sql_evidence import compare_sql, sql_inventory, sql_source


class QueryTest(unittest.TestCase):
    def test_generic_features(self):
        query = (b"-- private_marker\nSELECT a.team, count(*) FROM a JOIN b ON a.id=b.id "
                 b"WHERE a.active GROUP BY a.team;")
        item, = compare_sql(b"", query)["evidence"]
        self.assertEqual(item, dict(skill="sql", kind="query", line=2,
                                    features=["aggregate", "filter", "grouping", "join"]))

    def test_postgres_clues_and_utf8_offsets(self):
        sql = "-- café\nSELECT DISTINCT x FROM t;\n/* comment */\nSELECT DISTINCT ON (x) x FROM t;\nSELECT jsonb_agg(x) FROM t;"
        rows = compare_sql(b"", sql.encode())["evidence"]
        self.assertEqual([(item["skill"], item["line"]) for item in rows],
                         [("sql", 4), ("postgresql", 4), ("sql", 5), ("postgresql", 5)])
        self.assertEqual(rows[1]["features"], ["DISTINCT ON"])
        self.assertEqual(rows[3]["features"], ["JSONB"])

    def test_unreliable_signals(self):
        for sql in (b"-- SELECT count(*) FROM t", b"SELECT 'jsonb_agg(x) FROM y' FROM t",
                    b"SELECT * FROM t", b"SELECT * FROM t WHERE true", b"DROP TABLE x",
                    b"SELECT custom.jsonb_agg(x) FROM t", b"SELECT count(*) FROM x; SELECT avg(x) FROM t"):
            self.assertEqual(compare_sql(b"", sql)["evidence"], [])
        for bad in (b"\xff", b"SELECT (", b"SELECT 1\0", b"x"*65537):
            self.assertEqual(compare_sql(b"", bad), {"kind": "unreadable"})
        for path in ("tests/ok.sql", "backup.sql", "fixtures/sample.sql", "dump.sql", "test_query.sql"):
            self.assertFalse(sql_source(path))

    def test_stability_and_conservative_replacements(self):
        old = b"SELECT id FROM people WHERE age > 18"
        revised = b" -- note\nselect id from people where age>21;"
        self.assertEqual(compare_sql(old, revised)["evidence"], [])
        self.assertEqual(list(sql_inventory("q.sql", old).values()), list(sql_inventory("q.sql", revised).values()))
        self.assertEqual(compare_sql(old, b"SELECT id FROM people WHERE salary > 5")["evidence"], [])
        self.assertEqual(len(compare_sql(old, revised + b"\nSELECT sum(x) FROM t")["evidence"]), 1)
