"""Input-boundary tests: rejected evidence must not masquerade as a passed review."""
import copy
import io
import stat
import unittest
import warnings
import zipfile

from edition_switchyard.engine import RouteError, audit
from edition_switchyard.fixtures import CONTRACT, P, archive, bodies


def packed(entries, compression=zipfile.ZIP_STORED):
    stream = io.BytesIO()
    with warnings.catch_warnings(), zipfile.ZipFile(stream, "w", compression) as z:
        warnings.simplefilter("ignore", UserWarning)
        for name, content in entries:
            z.writestr(name, content)
    return stream.getvalue()


class IntakeBounds(unittest.TestCase):
    def setUp(self):
        self.old = archive("old")

    def rejected(self, data, code):
        with self.assertRaises(RouteError) as e:
            audit(self.old, data, CONTRACT)
        self.assertEqual(e.exception.to_dict()["code"], code)

    def test_regular_readable_archives_only(self):
        self.rejected(b"", "archive_limit")
        self.rejected(b"not an archive", "invalid_archive")
        self.rejected(packed([("file", b"data")], zipfile.ZIP_BZIP2), "unsupported_member")
        info = zipfile.ZipInfo("looks-like-html"); info.create_system = 3
        info.external_attr = (stat.S_IFLNK | 0o777) << 16
        self.rejected(packed([(info, b"destination")]), "unsupported_member")
        self.rejected(packed([("folder/", b"unexpected bytes")]), "unsupported_member")

    def test_member_paths_must_be_safe_unique_and_unambiguous(self):
        for path in ("../out", "/absolute", "a/../b", "a//b", "c:drive"):
            with self.subTest(path=path):
                self.rejected(packed([(path, b"")]), "unsafe_member")
        # Windows' ZIP writer canonicalizes backslashes. Modify both on-disk
        # filename fields, rather than accidentally testing the writer's cleanup.
        self.rejected(packed([("a~b",b"")]).replace(b"a~b", b"a\\b"), "unsafe_member")
        for names in (("a","A"),("a","a"),("file","FILE/child"),("top/","top")):
            with self.subTest(names=names):
                self.rejected(packed([(n,b"") for n in names]), "ambiguous_member")

    def test_archive_entry_count_limit(self):
        self.rejected(packed([(str(n),b"") for n in range(4097)]), "archive_limit")

    def test_document_limit_only_applies_when_document_is_read(self):
        values = bodies("old")
        values[P["fr14.install"]["member"]] = b"x"*((1 << 20)+1)
        self.rejected(packed(values.items()), "html_limit")
        values = bodies("old")
        values["assets/data.bin"] = b"x"*((1 << 20)+1)
        report = audit(self.old, packed(values.items()), CONTRACT)
        self.assertEqual(report["counts"]["remaining"], 0)

    def test_invalid_contract_shape_and_ambiguous_intent_fail_before_routing(self):
        for mutate in (
            lambda c: c.update(origin="https://example.invalid/subpath"),
            lambda c: c.update(mount="/manual/../"),
            lambda c: c.update(extra=True),
            lambda c: c["pages"].append(dict(c["pages"][0])),
            lambda c: c["pages"][0].update(member="wrong.html"),
            lambda c: c["journeys"][0].update(to="unknown.page"),
            lambda c: c["journeys"].append(dict(c["journeys"][0], id="different-check")),
            lambda c: c["alternates"][0].update(lang="de"),
            lambda c: c["journeys"][0].update(fallback={"to":"fr20.install","when":"target-member-absent"}),
            lambda c: c["journeys"][0].update(fallback={"to":"fr20.home","when":"whenever"}),
        ):
            c = copy.deepcopy(CONTRACT)
            mutate(c)
            with self.subTest(contract=c), self.assertRaises(RouteError) as e:
                audit(self.old,self.old,c)
            self.assertEqual(e.exception.code,"invalid_contract")

