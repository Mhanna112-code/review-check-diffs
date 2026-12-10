extends Node
## Walkthrough: signals. In the PR each one is new, modified or removed, and is named by
## signal_direct() (changed, nothing changed calls it), by signal_chain() (changed, and called by
## signal_top(), also changed), or by no changed function ("alone").


signal signal_modified_alone
signal signal_modified_direct
signal signal_modified_chain
signal signal_removed_alone
signal signal_removed_direct
signal signal_removed_chain


func _ready() -> void:
	signal_untouched()
	signal_direct()
	signal_top()


func signal_untouched() -> void:
	print(signal_modified_alone.get_name())


func signal_direct() -> void:
	print(signal_modified_direct.get_name(), signal_removed_direct.get_name())


func signal_top() -> void:
	signal_chain()


func signal_chain() -> void:
	print(signal_modified_chain.get_name(), signal_removed_chain.get_name())
