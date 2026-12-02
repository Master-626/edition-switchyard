"""Reader-destination obligations, not a generic link checker."""
import copy
import hashlib
import io
import unittest
import zipfile

from edition_switchyard.engine import RouteError, audit, apply_candidate, propose
from edition_switchyard.fixtures import CONTRACT, P, archive, bodies


SOURCE=P["fr14.install"]["member"]
DEST=P["fr20.install"]["member"]
DEST_URL=P["fr20.install"]["url"]
SOURCE_URL=P["fr14.install"]["url"]


def pack(members):
    buf=io.BytesIO()
    with zipfile.ZipFile(buf,"w",zipfile.ZIP_DEFLATED) as z:
        for path,data in members.items():z.writestr(path,data)
    return buf.getvalue()


def unpack(z):
    with zipfile.ZipFile(io.BytesIO(z)) as f:return {n:f.read(n) for n in f.namelist()}


def single(html,*,files=None,frag="linux",c=None):
    base=bodies("old")
    base[SOURCE]=('<!doctype html><html lang="fr"><head><meta charset="utf-8"></head><body>'+
                  html+'<main data-doc-id="fr14.install"></main></body></html>').encode()
    if files:base.update(files)
    contract=copy.deepcopy(c or CONTRACT)
    contract["journeys"]=[contract["journeys"][0]];contract["alternates"]=[]
    if frag is None:contract["journeys"][0].pop("fragment",None)
    else:contract["journeys"][0]["fragment"]=frag
    z=pack(base)
    return audit(z,z,contract)["checks"][0]["new"]


def link(href):
    return f'<a id="switch-edition" href="{href}">Change</a>'


class RouteChecks(unittest.TestCase):
    def test_demo_distinguishes_four_different_failures_and_a_contractual_fallback(self):
        r=audit(archive("old"),archive("new"),CONTRACT)
        self.assertEqual(r["counts"],{"checks":7,"old_pass":7,"new_pass":3,"regressions":4,"fixes":0,
                                     "remaining":4,"repairable":3})
        rows={v["id"]:v["new"] for v in r["checks"]}
        self.assertEqual(rows["switch-edition"]["status"],"wrong_language")
        self.assertEqual(rows["switch-language"]["status"],"missing_fragment")
        self.assertEqual(rows["head-lts-en"]["status"],"wrong_edition")
        self.assertEqual(rows["return-to-lts"]["status"],"missing_switcher")
        self.assertEqual(rows["auth-home-fallback"]["status"],"permitted_fallback")
        self.assertEqual(rows["auth-home-fallback"]["landed_page"],"fr20.home")
        self.assertEqual(len(propose(r)),3)

    def test_repaired_bytes_preserve_non_target_members_and_are_independently_reaudited(self):
        old,new=archive("old"),archive("new")
        r=audit(old,new,CONTRACT);ids=[e["id"] for e in propose(r)]
        out,receipt,after=apply_candidate(old,new,CONTRACT,{"audit_id":r["audit_id"],"selected_ids":ids})
        src,dst=unpack(new),unpack(out)
        self.assertEqual(list(src),list(dst))
        self.assertEqual([k for k in src if src[k]!=dst[k]],[SOURCE])
        self.assertEqual(dst[SOURCE],bodies("corrected")[SOURCE])
        self.assertEqual(dst["assets/chart.txt"],b"Reference chart\r\nDo not reformat this file.\r\n")
        self.assertEqual(after,audit(old,out,CONTRACT))
        self.assertEqual(receipt["output_sha256"],hashlib.sha256(out).hexdigest())
        self.assertEqual(receipt["re_audit_id"],after["audit_id"])
        self.assertEqual(after["counts"]["remaining"],1)
        self.assertEqual(audit(old,archive("corrected"),CONTRACT)["counts"]["remaining"],0)

    def test_missing_control_is_not_created_and_empty_approval_is_byte_identical(self):
        a,b=archive("old"),archive("new");r=audit(a,b,CONTRACT)
        with self.assertRaises(RouteError) as e:
            apply_candidate(a,b,CONTRACT,{"audit_id":r["audit_id"],"selected_ids":["return-to-lts"]})
        self.assertEqual(e.exception.code,"invalid_decision")
        raw,rec,ra=apply_candidate(a,b,CONTRACT,{"audit_id":r["audit_id"],"selected_ids":[]})
        self.assertEqual(raw,b);self.assertEqual(rec["after_remaining"],4);self.assertEqual(ra,r)

    def test_links_to_landing_pages_in_wrong_language_edition_or_topic_remain_failures(self):
        for pid,status in (("en20.install","wrong_language"),("fr14.install","wrong_edition"),("fr20.home","wrong_topic")):
            self.assertEqual(single(link(P[pid]["url"]+"#linux"))["status"],status)
        files={DEST:bodies("old")[DEST].replace(b'lang="fr"',b'lang="en"')}
        self.assertEqual(single(link(DEST_URL+"#linux"),files=files)["status"],"landing_identity")
        files={DEST:bodies("old")[DEST].replace(b'data-doc-id="fr20.install"',b'data-doc-id="en20.home"')}
        self.assertEqual(single(link(DEST_URL+"#linux"),files=files)["status"],"landing_identity")

    def test_no_fallback_if_intended_member_is_present_even_if_the_homepage_loads(self):
        m=bodies("old");m[P["fr20.auth"]["member"]]=b'<html lang="fr"><main data-doc-id="fr20.auth">Auth</main></html>'
        side=next(r["new"] for r in audit(archive("old"),pack(m),CONTRACT)["checks"] if r["id"]=="auth-home-fallback")
        self.assertEqual(side["status"],"wrong_topic")
        self.assertTrue(side["repairable"])

    def test_hashes_bind_old_build_new_build_and_contract_even_non_semantic_member_changes(self):
        a,b=archive("old"),archive("new");r=audit(a,b,CONTRACT)
        x=bodies("new");x["assets/plain.txt"]=b"extra member"
        c=copy.deepcopy(CONTRACT);c["pages"][0]["topic"]="new-label"
        for aa,bb,cc in ((pack(x),b,CONTRACT),(a,pack(x),CONTRACT),(a,b,c)):
            with self.assertRaises(RouteError) as e:
                apply_candidate(aa,bb,cc,{"audit_id":r["audit_id"],"selected_ids":[]})
            self.assertEqual(e.exception.code,"stale_audit")

    def test_unquoted_href_can_be_audited_but_not_automatically_rewritten(self):
        s=single(f'<a id="switch-edition" href={SOURCE_URL}>LTS</a>')
        self.assertEqual(s["status"],"wrong_edition");self.assertFalse(s["repairable"])

    def test_explicit_hidden_duplicate_or_script_dependent_switchers_are_not_evidence(self):
        a=link(DEST_URL+"#linux")
        for html,status in ((f"<aside hidden>{a}</aside>","hidden_switcher"),
                (f"<div style='display:none'>{a}</div>","hidden_switcher"),
                (f"<div aria-hidden='true'>{a}</div>","hidden_switcher"),
                (f"<template>{a}</template>","missing_switcher"),(a+a,"ambiguous_switcher"),
                (a.replace("href=", "href='/one' href="),"ambiguous_switcher"),
                (a.replace("href=", "onclick='return false' href="),"unsupported_navigation"),
                (a.replace("href=", "target='_blank' href="),"unsupported_navigation"),
                (a.replace("href=", "download href="),"unsupported_navigation"),
                ('<span id="switch-edition">only text</span>',"missing_switcher")):
            with self.subTest(html=html):
                s=single(html);self.assertEqual(s["status"],status);self.assertFalse(s["repairable"])

    def test_meta_refresh_and_directory_slash_normalization_give_explicit_chain(self):
        landing=DEST_URL+"#linux"
        m={"releases/start/index.html":('<html><head><meta http-equiv="refresh" content="0; URL='+
                                   landing+'"></head></html>').encode()}
        side=single(link("/manual/releases/start"),files=m)
        self.assertEqual(side["status"],"exact")
        self.assertEqual(side["chain"],["/manual/releases/start","/manual/releases/start/",landing])
        # Head canonical is metadata, never another HTTP or browser transition.
        m={"not-a-member-mapping.html":(
            '<html lang="fr"><head><link rel="canonical" href="'+landing+'"></head></html>').encode()}
        self.assertEqual(single(link("/manual/not-a-member-mapping.html"),files=m)["status"],"unknown_page")

    def test_redirect_loop_delayed_refresh_and_disallowed_external_urls_fail_closed(self):
        p="hop.html"
        for content,status in (("0;url=hop.html","redirect_loop"),("4;url="+DEST_URL,"unsupported_navigation"),
                               ("0;url=https://outside.invalid/","outside_mount")):
            doc=f'<html><head><meta http-equiv="refresh" content="{content}"></head></html>'.encode()
            self.assertEqual(single(link("/manual/hop.html"),files={p:doc})["status"],status)
        for url,status in (("https://outside.invalid/data","outside_mount"),("/other/manual/","outside_mount"),
                           ("javascript:void(0)","unsupported_navigation"),
                           ("/manual/%2E%2E/x","unsupported_navigation"),("/manual/%2fetc","unsupported_navigation"),
                           ("/manual/path/?ed=2","unsupported_navigation"),("abc//leaf","unsupported_navigation")):
            self.assertEqual(single(link(url))["status"],status)

    def test_anchor_fragment_is_exact_unique_and_percent_decoded(self):
        html=bodies("old")[DEST].replace(b'id="linux"','id="café"'.encode())
        self.assertEqual(single(link(DEST_URL+"#caf%C3%A9"),files={DEST:html},frag="café")["status"],"exact")
        self.assertEqual(single(link(DEST_URL+"#packages"))["status"],"wrong_fragment")
        dupe=bodies("old")[DEST].replace(b'id="packages"',b'id="linux"')
        self.assertEqual(single(link(DEST_URL+"#linux"),files={DEST:dupe})["status"],"ambiguous_fragment")
        self.assertEqual(single(link(DEST_URL+"#none"))["status"],"missing_fragment")

    def test_a_single_head_base_resolves_href_under_mount_and_alternate_must_be_in_head(self):
        m=bodies("old");m[SOURCE]=m[SOURCE].replace(b"<head>",b'<head><base href="/manual/fr/2.0/">')
        m[SOURCE]=m[SOURCE].replace((DEST_URL+'#linux').encode(),b'setup/#linux')
        rows={v["id"]:v["new"] for v in audit(archive("old"),pack(m),CONTRACT)["checks"]}
        self.assertEqual(rows["switch-edition"]["status"],"exact")
        pattern=b'<link rel="alternate" hreflang="en" href="'+P["en14.install"]["url"].encode()+b'">'
        m[SOURCE]=m[SOURCE].replace(pattern,b'').replace(b'<body>',b'<body>'+pattern)
        row=next(v for v in audit(archive("old"),pack(m),CONTRACT)["checks"] if v["id"]=="head-lts-en")
        self.assertEqual(row["new"]["status"],"missing_alternate")

    def test_deterministic_surgical_patch_preserves_bom_crlf_multibyte_entities_and_quotes(self):
        m=bodies("new")
        old=b'<a id="switch-edition" href="'+P["en20.install"]["url"].encode()+b'#linux">'
        new=(b"<a title='do not change href=&quot;sample&quot;' data-extra='1' id='switch-edition' "
             b"href = '"+P["en20.install"]["url"].encode()+b"#linux'>")
        m[SOURCE]=b"\xef\xbb\xbf"+m[SOURCE].replace(old,new).replace(b"<nav>",'<nav><!--早期版 🧭-->'.encode()).replace(b"\n",b"\r\n")
        a,b=archive("old"),pack(m);r=audit(a,b,CONTRACT)
        decision={"audit_id":r["audit_id"],"selected_ids":["switch-edition"]}
        o,receipt,ra=apply_candidate(a,b,CONTRACT,decision)
        self.assertEqual(unpack(o)[SOURCE],m[SOURCE].replace(b"href = '"+P["en20.install"]["url"].encode()+b"#linux'",
                                                            b"href = '"+DEST_URL.encode()+b"#linux'"))
        self.assertEqual(ra["counts"]["remaining"],3)
        self.assertEqual(apply_candidate(a,b,CONTRACT,decision)[0],o)

    def test_fragment_must_exist_on_proposed_target_and_nonunique_elements_never_receive_repair(self):
        m=bodies("new")
        m[DEST]=m[DEST].replace(b'id="linux"',b'id="renamed"')
        a,b=archive("old"),pack(m)
        r=audit(a,b,CONTRACT)
        self.assertFalse(next(x["new"]["repairable"] for x in r["checks"] if x["id"]=="switch-edition"))


if __name__=="__main__":
    unittest.main()
