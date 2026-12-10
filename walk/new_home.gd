extends Node
## Walkthrough: a new file. wrap_gift moved here unchanged, tag_price moved here and changed.

const GIFT_LIMIT := 3
const WRAP_COST := 3   # moved here from old_home.gd and changed (2 -> 3)


func _ready() -> void:
	print(wrap_gift("box"), tag_price(GIFT_LIMIT), WRAP_COST)


func wrap_gift(item: String) -> String:
	return "[" + item + "]"


func tag_price(price: int) -> String:
	return str(price) + " gold"
