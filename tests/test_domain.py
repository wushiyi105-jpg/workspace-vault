import unittest

from app import domain


class WorkspaceVaultTest(unittest.TestCase):
    def test_viewer_cannot_add_artifact(self):
        with self.assertRaises(ValueError):
            domain.create({"project": "p", "owner": "o", "members": "v:viewer", "actor": "v", "artifact": "a", "source": "s", "visibility": "project"})

    def test_private_access_limited(self):
        result = domain.create({"project": "p", "owner": "o", "members": "a:admin\nv:viewer", "actor": "a", "artifact": "x", "source": "s", "visibility": "private"})
        self.assertEqual(result["access"], ["a", "o"])
