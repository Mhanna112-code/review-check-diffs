extends Node
## Walkthrough: named enums. In the PR each one is new, modified or removed, and is named by
## enum_direct() (changed, nothing changed calls it), by enum_chain() (changed, and called by
## enum_top(), also changed), or by no changed function ("alone").


enum EnumModifiedAlone { SMALL, LARGE, HUGE }
enum EnumModifiedDirect { SMALL, LARGE, HUGE }
enum EnumModifiedChain { SMALL, LARGE, HUGE }
enum EnumNewDirect { SMALL, LARGE }
enum EnumNewChain { SMALL, LARGE }


func _ready() -> void:
	enum_untouched()
	enum_direct()
	enum_top()


func enum_untouched() -> void:
	print(EnumModifiedAlone.SMALL)


func enum_direct() -> void:
	print(EnumModifiedDirect.SMALL, EnumNewDirect.SMALL)


func enum_top() -> void:
	print("enum_top runs enum_chain")
	enum_chain()


func enum_chain() -> void:
	print(EnumModifiedChain.SMALL, EnumNewChain.SMALL)
