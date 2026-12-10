extends Node
## Walkthrough: in the PR this file's code moves to new_home.gd, and this file is removed.


func wrap_gift(item: String) -> String:
	return "[" + item + "]"


func tag_price(price: int) -> String:
	return str(price) + " coins"
