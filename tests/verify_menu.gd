extends SceneTree

## godot --headless --path <proj> -s res://tests/verify_menu.gd
var failures: Array[String] = []


func _initialize() -> void:
	call_deferred("_run")


func _check(condition: bool, message: String) -> void:
	if not condition:
		failures.append(message)


func _run() -> void:
	_check(ProjectSettings.get_setting("application/run/main_scene") == "res://menu/Menu.tscn", "主场景应为 Menu")
	root.size = Vector2i(720, 1600)
	var menu = load("res://menu/Menu.tscn").instantiate()
	root.add_child(menu)
	await process_frame
	await process_frame
	var list: VBoxContainer = menu.get_node("Menu/Margin/Scroll/Content/List")
	var back: Button = menu.get_node("DemoView/Layout/Back")
	_check(list.get_child_count() == 4, "应提供四个演示入口")
	for entry in [{"id": "home2", "tabs": 2}, {"id": "two_tabs", "tabs": 2}, {"id": "five_tabs", "tabs": 5}, {"id": "reels", "tabs": 0}]:
		var button := list.get_node_or_null(entry.id) as Button
		_check(button != null, "缺少入口 %s" % entry.id)
		if button == null:
			continue
		button.pressed.emit()
		await process_frame
		await process_frame
		var demo = menu.active_demo
		_check(demo != null and demo.is_inside_tree(), "%s 未打开" % entry.id)
		_check(not menu.get_node("Menu").visible and back.is_visible_in_tree(), "%s 的返回按钮不可见" % entry.id)
		if demo != null:
			_check(absf(demo.size.x - 720.0) < 1.0 and demo.size.y <= 1600.0, "%s 超出竖屏布局" % entry.id)
		if demo != null and entry.tabs > 0:
			var bar: BottomBar = demo.get_node("BottomBar")
			_check(bar._order.size() == entry.tabs, "%s 标签数量不正确" % entry.id)
			if bar._order.size() > 1:
				var target: StringName = bar._order[1]
				demo.switch_to(target)
				_check(demo.current_tab == target, "%s 标签切换失败" % entry.id)
		elif demo != null:
			var spin: Button = demo.get_node("Panel/VBox/Controls/SpinButton")
			spin.pressed.emit()
			_check(spin.disabled, "数字滚轮未开始旋转")
		back.pressed.emit()
		await process_frame
		_check(menu.active_demo == null and menu.get_node("Menu").visible, "%s 返回失败" % entry.id)
		_check(menu.get_node("DemoView/Layout/DemoHost").get_child_count() == 0, "%s 返回后未卸载演示" % entry.id)
	# 演示卸载时若仍有延迟操作，不应继续访问已释放的节点。
	await create_timer(0.7).timeout
	var cancel_button: Button = list.get_node("home2")
	cancel_button.pressed.emit()
	await process_frame
	var cancel := InputEventAction.new()
	cancel.action = "ui_cancel"
	cancel.pressed = true
	menu._unhandled_input(cancel)
	_check(menu.active_demo == null, "ui_cancel 未返回菜单")
	menu.queue_free()
	await process_frame
	if failures.is_empty():
		print("=== MENU ALL PASS ===")
	else:
		for failure in failures:
			printerr(failure)
	quit(0 if failures.is_empty() else 1)
