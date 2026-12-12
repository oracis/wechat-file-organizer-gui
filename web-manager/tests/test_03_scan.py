# -*- coding: utf-8 -*-
"""单元 / 集成测试：微信源目录扫描、归档目录读取、空间分析、内容索引与检索。"""
import os
import sys
import time
import threading
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from sandbox import Sandbox  # noqa: E402
import wechat_manager as m  # noqa: E402


def build_wechat_tree(sb):
    """构造两套账号结构 + 若干应被跳过的干扰项。"""
    sb.mkwechat("acc1", "2026-11", "张三-合同.pdf", b"PDF-1")
    sb.mkwechat("acc1", "2026-11", "李四-报告.docx", b"DOC-2", sub="sub")
    sb.mkwechat("acc1", "2026-12", "photo.png", b"PNG-3")
    sb.mkwechat("acc2", "2026-10", "老版.doc", b"OLD-4", legacy=True)
    # 应跳过：缓存目录、临时扩展名、缩略图、隐藏目录、attach 缓存
    sb.mkwechat("acc1", "2026-12", "cached.jpg", b"C", sub="cache")
    sb.mkwechat("acc1", "2026-12", "data.dat", b"D")
    sb.mkwechat("acc1", "2026-12", "pic_thumb.jpg", b"T")
    sb.mkfile(os.path.join("acc1", "msg", "file", "2026-12", ".hidden", "h.pdf"), b"H")
    sb.mkfile(os.path.join("acc1", "msg", "attach", "附件.pdf"), b"A")


class TestSourceFiles(unittest.TestCase):
    def test_scans_both_layouts_and_skips_noise(self):
        with Sandbox() as sb:
            build_wechat_tree(sb)
            files = m.source_files([sb.src])
            names = sorted(f["name"] for f in files)
            self.assertEqual(names, ["photo.png", "张三-合同.pdf", "李四-报告.docx", "老版.doc"])

    def test_metadata_fields(self):
        with Sandbox() as sb:
            build_wechat_tree(sb)
            files = {f["name"]: f for f in m.source_files([sb.src])}
            doc = files["张三-合同.pdf"]
            self.assertEqual(doc["month"], "2026-11")
            self.assertEqual(doc["account"], "acc1")
            self.assertEqual(doc["cat"], "documents")
            self.assertEqual(doc["sender"], "张三")
            self.assertEqual(doc["tags"], [])
            self.assertEqual(doc["size"], len(b"PDF-1"))
            self.assertEqual(files["老版.doc"]["account"], "acc2")
            self.assertEqual(files["photo.png"]["cat"], "images")

    def test_month_from_nested_path(self):
        with Sandbox() as sb:
            p = sb.mkwechat("acc1", "2026-07", "x.pdf", b"x", sub="2026-07/深层")
            files = m.source_files([sb.src])
            self.assertEqual(len(files), 1)
            self.assertEqual(files[0]["month"], "2026-07")

    def test_enumerate_accounts(self):
        with Sandbox() as sb:
            build_wechat_tree(sb)
            self.assertEqual(m.enumerate_accounts(), ["acc1", "acc2"])

    def test_empty_roots(self):
        with Sandbox():
            self.assertEqual(m.source_files([]), [])

    def test_all_source_roots_merges_manual_and_skips_missing(self):
        with Sandbox() as sb:
            extra = os.path.join(sb.tmp, "extra")
            os.makedirs(extra)
            m.CFG["source_dirs"] = [sb.src, extra, os.path.join(sb.tmp, "gone")]
            roots = m.all_source_roots()
            self.assertIn(os.path.abspath(sb.src), roots)
            self.assertIn(os.path.abspath(extra), roots)
            self.assertNotIn(os.path.abspath(os.path.join(sb.tmp, "gone")), roots)

    def test_csv_file_is_documents(self):
        # 回归：清单类 csv 也应被当作文档正常扫描
        with Sandbox() as sb:
            sb.mkwechat("acc1", "2026-11", "清单.csv", b"a,b")
            files = m.source_files([sb.src])
            self.assertEqual(files[0]["cat"], "documents")


class TestDestFiles(unittest.TestCase):
    def test_category_from_first_segment(self):
        with Sandbox() as sb:
            sb.mkfile("文档/a.pdf", b"A", base=sb.dest)
            sb.mkfile("图片/b.jpg", b"B", base=sb.dest)
            sb.mkfile("杂项/c.bin", b"C", base=sb.dest)
            sb.mkfile("top.txt", b"T", base=sb.dest)
            fs = {f["rel"]: f for f in m.dest_files()}
            self.assertEqual(fs["文档/a.pdf"]["cat"], "documents")
            self.assertEqual(fs["文档/a.pdf"]["cat_zh"], "文档")
            self.assertEqual(fs["图片/b.jpg"]["cat"], "images")
            self.assertEqual(fs["杂项/c.bin"]["cat"], "others")
            self.assertEqual(fs["top.txt"]["cat"], "others")

    def test_sender_and_tags_included(self):
        with Sandbox() as sb:
            p = sb.mkfile("文档/张三-合同.pdf", b"A", base=sb.dest)
            m.set_tags(p, ["重要"])
            f = m.dest_files()[0]
            self.assertEqual(f["sender"], "张三")
            self.assertEqual(f["tags"], ["重要"])

    def test_missing_dest_returns_empty(self):
        with Sandbox():
            m.CFG["dest_dir"] = os.path.join(os.path.dirname(__file__), "no_such_dest")
            self.assertEqual(m.dest_files(), [])

    def test_dest_hashes(self):
        with Sandbox() as sb:
            a = sb.mkfile("文档/a.pdf", b"same", base=sb.dest)
            b = sb.mkfile("文档/b.pdf", b"same", base=sb.dest)
            c = sb.mkfile("文档/c.pdf", b"diff", base=sb.dest)
            self.assertEqual(m.dest_hashes(), {m.sha256(a), m.sha256(c)})
            self.assertEqual(m.sha256(a), m.sha256(b))


class TestStatsAndDashboard(unittest.TestCase):
    def test_stat_by_cat(self):
        fs = [{"cat": "documents", "size": 10}, {"cat": "documents", "size": 5},
              {"cat": "images", "size": 2}]
        self.assertEqual(m._stat_by_cat(fs), {
            "documents": {"count": 2, "bytes": 15},
            "images": {"count": 1, "bytes": 2}})

    def test_brief_contains_level(self):
        x = m._brief({"path": "p", "name": "setup.exe", "size": 1, "mtime": 0,
                      "cat": "others", "rel": "setup.exe", "account": "acc"})
        self.assertEqual(x["level"], "risk")
        self.assertEqual(x["account"], "acc")
        self.assertIn("path", x)

    def test_dashboard_counts_and_duplicates(self):
        with Sandbox() as sb:
            build_wechat_tree(sb)
            sb.mkfile("文档/a.pdf", b"d" * 2048, base=sb.dest)
            sb.mkfile("文档/a副本.pdf", b"d" * 2048, base=sb.dest)
            sb.mkfile("文档/big.bin", b"x" * 4096, base=sb.dest)
            sb.mkfile("文档/setup.exe", b"E", base=sb.dest)
            data = m.dashboard_data()
            self.assertEqual(data["total_count"], 4)
            self.assertEqual(data["total_bytes"], 2048 * 2 + 4096 + 1)
            self.assertEqual(data["by_cat"]["documents"]["count"], 4)  # 分类按一级目录判定
            self.assertEqual(len(data["src_accounts"]), 2)
            self.assertEqual(data["src_total_count"], 4)
            self.assertEqual(len(data["dups"]), 1)
            self.assertEqual(data["dup_waste"], 2048)   # 小于 1KB 的副本不参与重复检测
            self.assertEqual([x["name"] for x in data["risk"]], ["setup.exe"])
            self.assertEqual(data["big"][0]["name"], "big.bin")


class TestScanWorker(unittest.TestCase):
    def test_scan_finds_only_new_files(self):
        with Sandbox() as sb:
            build_wechat_tree(sb)
            # 归档里已有一份内容相同的副本 → 不应重复报告
            sb.mkfile("文档/副本.pdf", b"PDF-1", base=sb.dest)
            self.assertTrue(m.start_scan({}))
            st = sb.wait_task(m.scan_status)
            self.assertEqual(st["phase"], "done", st)
            names = sorted(f["name"] for f in st["files"])
            # 张三-合同.pdf 的内容已在归档里 → 不重复报告
            self.assertEqual(names, ["photo.png", "李四-报告.docx", "老版.doc"])
            self.assertEqual(st["source_files"], 4)
            self.assertFalse(st["running"])

    def test_scan_filters_by_cat_month_and_size(self):
        with Sandbox() as sb:
            build_wechat_tree(sb)
            sb.mkwechat("acc1", "2026-12", "big.pdf", b"x" * 5000)
            self.assertTrue(m.start_scan({"cats": ["documents"], "month_from": "2026-12"}))
            st = sb.wait_task(m.scan_status)
            self.assertEqual(st["phase"], "done", st)
            self.assertEqual(sorted(f["name"] for f in st["files"]), ["big.pdf"])
            for f in st["files"]:
                self.assertEqual(f["cat"], "documents")
                self.assertGreaterEqual(f["month"], "2026-12")

            self.assertTrue(m.start_scan({"size_min": 1000}))
            st = sb.wait_task(m.scan_status)
            self.assertEqual([f["name"] for f in st["files"]], ["big.pdf"])

    def test_scan_without_sources_reports_error(self):
        with Sandbox() as sb:
            m.CFG["source_dirs"] = []
            self.assertTrue(m.start_scan({}))
            st = sb.wait_task(m.scan_status)
            self.assertEqual(st["phase"], "error")
            self.assertTrue(st["message"])

    def test_scan_auto_applies_auto_rules(self):
        with Sandbox() as sb:
            sb.mkwechat("acc1", "2026-11", "张三-合同.pdf", b"PDF-AUTO")
            m.rule_save({"name": "自动归档张三", "enabled": True, "auto": True,
                         "sender": "张三", "subdir": "自动/张三",
                         "template": "[原名]", "tag": "重点"})
            self.assertTrue(m.start_scan({}))
            st = sb.wait_task(m.scan_status)
            self.assertEqual(st["phase"], "done", st)
            self.assertEqual(st.get("auto_archived"), 1, st)
            target = os.path.join(sb.dest, "自动", "张三", "张三-合同.pdf")
            self.assertTrue(os.path.isfile(target))
            self.assertIn("重点", m.tags_of(target))

    def test_start_scan_refuses_when_already_running(self):
        with Sandbox() as sb:
            with m.SCAN_LOCK:
                m.SCAN["running"] = True
            try:
                self.assertFalse(m.start_scan({}))
            finally:
                sb.reset_tasks()

    def test_cancel_makes_wait_return_false(self):
        with Sandbox() as sb:
            with m.SCAN_LOCK:
                m.SCAN["cancelled"] = True
            self.assertFalse(m._scan_wait())
            sb.reset_tasks()

    def test_pause_blocks_until_resumed(self):
        with Sandbox() as sb:
            m.SCAN_PAUSE_EV.clear()
            result = []
            t = threading.Thread(target=lambda: result.append(m._scan_wait()))
            t.start()
            t.join(0.2)
            self.assertTrue(t.is_alive(), "暂停状态下不应返回")
            m.SCAN_PAUSE_EV.set()
            t.join(2)
            self.assertEqual(result, [True])


class TestIndexAndSearch(unittest.TestCase):
    def test_index_and_search_flow(self):
        with Sandbox() as sb:
            a = sb.mkfile("文档/发票.txt", "发票 金额 9999 合同编号 A-1".encode("utf-8"), base=sb.dest)
            b = sb.mkfile("文档/纪要.md", b"Meeting Notes Invoice Total 1200", base=sb.dest)
            sb.mkfile("文档/忽略.bin", b"\x00\x01", base=sb.dest)
            self.assertTrue(m.start_index({}))
            st = sb.wait_task(m.index_status)
            self.assertEqual(st["phase"], "done", st)
            self.assertEqual(st["added"], 2)
            self.assertEqual(st["errors"], 0)
            self.assertEqual(st["indexed"], 2)

            r = m.search_content("发票")
            self.assertEqual(len(r), 1)
            self.assertEqual(r[0]["name"], "发票.txt")
            self.assertIn("发票", r[0]["snippet"])
            self.assertEqual(len(m.search_content("发票 9999")), 1)
            self.assertEqual(m.search_content("发票 不存在"), [])
            self.assertEqual(m.search_content("   "), [])
            self.assertEqual(len(m.search_content("invoice")), 1)   # 大小写不敏感

            # 二次索引：mtime/size 未变 → 全部跳过
            self.assertTrue(m.start_index({}))
            st = sb.wait_task(m.index_status)
            self.assertEqual(st["skipped"], 2)
            self.assertEqual(st["added"], 0)

            # 修改内容 → 更新
            time.sleep(0.01)
            with open(a, "wb") as f:
                f.write("发票 金额 8888".encode("utf-8"))
            os.utime(a, None)
            self.assertTrue(m.start_index({}))
            st = sb.wait_task(m.index_status)
            self.assertEqual(st["updated"], 1)
            self.assertEqual(len(m.search_content("8888")), 1)
            self.assertEqual(m.search_content("9999"), [])

            # 删除源文件 → 索引清理
            os.remove(b)
            self.assertTrue(m.start_index({}))
            sb.wait_task(m.index_status)
            self.assertEqual(m.search_content("invoice"), [])
            self.assertEqual(m.index_status()["indexed"], 1)

    def test_include_sources_option(self):
        with Sandbox() as sb:
            sb.mkwechat("acc1", "2026-11", "群公告.txt", "群公告：周五交表".encode("utf-8"))
            self.assertTrue(m.start_index({"include_sources": True}))
            st = sb.wait_task(m.index_status)
            self.assertEqual(st["added"], 1, st)
            self.assertEqual(len(m.search_content("周五交表")), 1)

    def test_start_index_refuses_when_running(self):
        with Sandbox() as sb:
            with m.INDEX_LOCK:
                m.INDEX["running"] = True
            try:
                self.assertFalse(m.start_index({}))
            finally:
                sb.reset_tasks()

    def test_index_wait_cancel(self):
        with Sandbox() as sb:
            with m.INDEX_LOCK:
                m.INDEX["cancelled"] = True
            self.assertFalse(m._index_wait())
            sb.reset_tasks()

    def test_corrupt_index_treated_as_empty(self):
        with Sandbox() as sb:
            os.makedirs(os.path.dirname(m.INDEX_PATH), exist_ok=True)
            with open(m.INDEX_PATH, "w", encoding="utf-8") as f:
                f.write("{broken")
            self.assertEqual(m.load_index(), {})
            self.assertEqual(m.search_content("x"), [])
            self.assertEqual(m.index_status()["indexed"], 0)


if __name__ == "__main__":
    unittest.main(verbosity=2)
