extends Control

## 在此添加演示，scene 会被打包进导出项目；可选 preset 在节点进入场景树前设置。
const DEMOS := [
	{"id": "home2", "title": "BottomBar · 探索与背包", "description": "贴图按钮与图标放大上移", "scene": preload("res://home/home2.tscn")},
	{"id": "two_tabs", "title": "BottomBar · 双按钮", "description": "闯关与更多，演示组合选中效果", "scene": preload("res://home/Home.tscn"), "preset": Home.DemoPreset.TWO_TABS},
	{"id": "five_tabs", "title": "BottomBar · 五按钮", "description": "基地、英雄、战役、活动与商店", "scene": preload("res://home/Home.tscn"), "preset": Home.DemoPreset.FIVE_TABS},
	{"id": "reels", "title": "老虎机数字滚轮", "description": "输入目标数字，查看滚动和运动模糊", "scene": preload("res://Main.tscn")},
]

@onready var _menu: Control = $Menu
@onready var _list: VBoxContainer = $Menu/Margin/Scroll/Content/List
@onready var _demo_view: Control = $DemoView
@onready var _demo_host: Control = $DemoView/Layout/DemoHost
@onready var _back: Button = $DemoView/Layout/Back

var active_demo: Node = null


func _ready() -> void:
	_back.pressed.connect(return_to_menu)
	for demo in DEMOS:
		var button := Button.new()
		button.name = demo.id
		button.text = "%s\n%s" % [demo.title, demo.description]
		button.custom_minimum_size = Vector2(0, 130)
		button.size_flags_horizontal = Control.SIZE_EXPAND_FILL
		button.add_theme_font_size_override("font_size", 24)
		button.pressed.connect(_open_demo.bind(demo))
		_list.add_child(button)


func _open_demo(demo: Dictionary) -> void:
	if active_demo != null:
		return
	var instance: Control = demo.scene.instantiate()
	if demo.has("preset"):
		instance.demo_preset = demo.preset
	_demo_host.add_child(instance)
	instance.set_anchors_and_offsets_preset(Control.PRESET_FULL_RECT)
	active_demo = instance
	_menu.hide()
	_demo_view.show()
	_back.grab_focus()


func return_to_menu() -> void:
	if active_demo == null:
		return
	_demo_host.remove_child(active_demo)
	active_demo.queue_free()
	active_demo = null
	_demo_view.hide()
	_menu.show()


func _unhandled_input(event: InputEvent) -> void:
	if active_demo != null and event.is_action_pressed("ui_cancel"):
		return_to_menu()
		get_viewport().set_input_as_handled()
