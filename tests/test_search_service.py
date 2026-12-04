import unittest

from sqlalchemy.dialects import postgresql

from app.services.search import search_academics


class EmptyResult:
    def all(self):
        return []


class CapturingSession:
    def __init__(self):
        self.statements = []

    async def scalars(self, statement):
        self.statements.append(statement)
        return EmptyResult()

    async def execute(self, statement):
        self.statements.append(statement)
        return EmptyResult()


class SearchServiceTests(unittest.IsolatedAsyncioTestCase):
    async def test_faculty_search_does_not_reference_materials(self):
        db = CapturingSession()

        await search_academics(db, "science", category="faculties")

        sql = str(db.statements[0].compile(dialect=postgresql.dialect()))
        self.assertNotIn("materials", sql)

    async def test_material_search_excludes_unapproved_materials(self):
        db = CapturingSession()

        await search_academics(db, "science", category="materials")

        sql = str(db.statements[0].compile(dialect=postgresql.dialect()))
        self.assertIn("materials.is_approved IS true", sql)


if __name__ == "__main__":
    unittest.main()
