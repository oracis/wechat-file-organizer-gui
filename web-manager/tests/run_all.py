# -*- coding: utf-8 -*-
"""一键运行全部测试。

用法：
    py -3 tests/run_all.py            # 全部
    py -3 tests/run_all.py -v         # 详细输出
    py -3 tests/test_05_backup.py     # 也可以单跑某一层

分层说明：
    00 沙箱自检       —— 确认测试不会碰用户真实数据
    01 纯函数          —— 命名模板、发送人推断、文本提取、规则归一化
    02 存储            —— 标签、发送人、埋点、报告、配置、目录迁移
    03 扫描/索引       —— 微信目录解析、筛选、空间分析、全文检索
    04 回收站          —— 移入、列出、恢复、彻底删除
    05 备份            —— 创建、清单、详情、恢复、删除、自定义目录
    06 归档规则        —— 匹配、预览、执行、去重、CRUD、持久化
    07 HTTP 接口       —— 全部 GET/POST、Range、安全边界、畸形参数
    08 静态检查        —— HTML/JS 结构、i18n、接口覆盖、bat 规范、回归项
    09 端到端          —— 按真实使用顺序跑完整流程
"""
import os
import sys
import time
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
BASE = os.path.dirname(HERE)
if BASE not in sys.path:
    sys.path.insert(0, BASE)


def main():
    verbose = "-v" in sys.argv or "--verbose" in sys.argv
    started = time.time()
    suite = unittest.TestLoader().discover(HERE, pattern="test_*.py", top_level_dir=HERE)
    total = suite.countTestCases()
    print("=" * 60)
    print("微信文档管理器 · 测试套件")
    print("用例总数：%d" % total)
    print("=" * 60)
    result = unittest.TextTestRunner(stream=sys.stdout, verbosity=2 if verbose else 1).run(suite)
    elapsed = time.time() - started
    print("-" * 60)
    print("运行 %d 个用例，耗时 %.1fs" % (result.testsRun, elapsed))
    print("通过 %d，失败 %d，错误 %d，跳过 %d" % (
        result.testsRun - len(result.failures) - len(result.errors) - len(result.skipped),
        len(result.failures), len(result.errors), len(result.skipped)))
    if result.failures or result.errors:
        print("\n需要修复：")
        for case, _tb in result.failures:
            print("  [失败] %s" % case)
        for case, _tb in result.errors:
            print("  [错误] %s" % case)
        return 1
    print("全部测试通过")
    return 0


if __name__ == "__main__":
    sys.exit(main())
