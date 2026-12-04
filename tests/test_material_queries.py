import unittest

from sqlalchemy.dialects import postgresql

from app.models import Profile
from app.routes.materials import _material_query


class MaterialQueryTests(unittest.TestCase):
    def test_anonymous_material_query_compiles(self):
        query = _material_query(None)

        query.compile(dialect=postgresql.dialect())

    def test_authenticated_material_query_compiles(self):
        query = _material_query(Profile(id=7))

        query.compile(dialect=postgresql.dialect())


if __name__ == "__main__":
    unittest.main()
