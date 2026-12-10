extends Node
## Walkthrough: signals. In the PR each one is new, modified or removed, and is named by
## signal_direct() (changed, nothing changed calls it), by signal_chain() (changed, and called by
## signal_top(), also changed), or by no changed function ("alone").


signal signal_modified_alone(amount: int)
signal signal_modified_direct(amount: int)
signal signal_modified_chain(amount: int)
signal signal_new_direct
signal signal_new_chain


func _ready() -> void:
	signal_untouched()
	signal_direct()
	signal_top()


func signal_untouched() -> void:
	print(signal_modified_alone.get_name())


func signal_direct() -> void:
	print(signal_modified_direct.get_name(), signal_new_direct.get_name())


func signal_top() -> void:
	print("signal_top runs signal_chain")
	signal_chain()


func signal_chain() -> void:
	print(signal_modified_chain.get_name(), signal_new_chain.get_name())
