## 演示菜单

项目从 `Menu.tscn` 启动，提供探索与背包、双按钮、五按钮及数字滚轮四个演示。演示顶部的返回按钮或 `ui_cancel`（Esc）回到菜单；返回时演示实例被销毁，再次进入会重置其状态。

扩展入口时，在 `Menu.gd` 的 `DEMOS` 中添加唯一 `id`、`title`、`description` 和预加载的 `PackedScene`；Home 示例还可设置 `preset`。菜单在加入场景树前设置 preset，避免错过演示的初始化。

使用 Godot 4.7 导入资源后运行验证：

```sh
godot --headless --editor --import --quit
godot --headless -s res://tests/verify_menu.gd
godot --headless -s res://tests/verify_bottom_bar.gd
python3 -m unittest discover -s tests -p 'test_*.py' -v
```
