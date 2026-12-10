extends Node
## Walkthrough: everything else the map shows.


func _ready() -> void:
	extras_first()
	extras_second()
	extras_note()
	extras_doc()


func extras_first() -> void:
	print(extras_shared())


func extras_second() -> void:
	print(extras_shared())


func extras_shared() -> int:
	return 10


func extras_note() -> void:
	# a comment
	print("note")


## A ## line.
func extras_doc() -> void:
	print("doc")
