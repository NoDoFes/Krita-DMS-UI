"""item delegate 包装链的小工具。

本插件有多个补丁会给同一个 view 装 delegate 包装层（笔刷锁图标、混合模式
分类标题、资源网格）。包装层之间没有统一的所有权协议，早期实现会在每次
POLISH/SHOW 时互相再包一层，并把「旧的」包装层 ``deleteLater()`` 掉——而它
可能仍是另一层包装的底层 delegate，绘制时就会访问已删除的 C++ 对象。

这里的工具让各方在包装之前先看清整条链：

- ``alive()``：对象存在且未被 Qt 销毁；
- ``delegate_chain()``：沿 ``_base`` / ``_base_delegate`` 展开，跳过已删除对象；
- ``chain_has()`` / ``chain_contains()``：链上是否已经有某类 / 某个包装层。

约定：

1. 包装层必须把底层 delegate 存在 ``_base`` 或 ``_base_delegate`` 里；
2. 包装前先查链，链上已有同类包装就不要重复包；
3. 不要主动 delete 链上的任何对象——包装层都挂在 view 上（``parent=view``），
   交给 Qt 的父子关系统一回收，避免出现悬空引用。
"""

from .qt_compat import sip

CHAIN_LIMIT = 8


def alive(obj):
    """对象存在且未被 Qt 销毁。"""
    if obj is None:
        return False
    try:
        return not sip.isdeleted(obj)
    except TypeError:
        # 不是 SIP 包装对象（例如纯 Python 对象），按存活处理。
        return True


def delegate_chain(delegate):
    """沿 ``_base`` / ``_base_delegate`` 展开包装链，跳过已删除对象。"""
    chain = []
    seen = set()
    current = delegate
    depth = 0
    while alive(current) and depth < CHAIN_LIMIT:
        key = id(current)
        if key in seen:
            break
        seen.add(key)
        chain.append(current)
        nxt = getattr(current, "_base", None)
        if nxt is None:
            nxt = getattr(current, "_base_delegate", None)
        current = nxt
        depth += 1
    return chain


def chain_has(delegate, cls):
    """链上是否已经有某个类型的包装层。"""
    return any(isinstance(item, cls) for item in delegate_chain(delegate))


def chain_contains(delegate, target):
    """链上是否包含某个具体的包装层对象。"""
    if target is None:
        return False
    return any(item is target for item in delegate_chain(delegate))


__all__ = ["CHAIN_LIMIT", "alive", "delegate_chain", "chain_has", "chain_contains"]
