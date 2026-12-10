extends Node
## Walkthrough: named enums. In the PR each one is new, modified or removed, and is named by
## enum_direct() (changed, nothing changed calls it), by enum_chain() (changed, and called by
## enum_top(), also changed), or by no changed function ("alone").


enum EnumModifiedAlone { SMALL, LARGE }
enum EnumModifiedDirect { SMALL, LARGE }
enum EnumModifiedChain { SMALL, LARGE }
enum EnumRemovedAlone { SMALL, LARGE }
enum EnumRemovedDirect { SMALL, LARGE }
enum EnumRemovedChain { SMALL, LARGE }


func _ready() -> void:
	enum_untouched()
	enum_direct()
	enum_top()


func enum_untouched() -> void:
	print(EnumModifiedAlone.SMALL)


func enum_direct() -> void:
	print(EnumModifiedDirect.SMALL, EnumRemovedDirect.SMALL)


func enum_top() -> void:
	enum_chain()


func enum_chain() -> void:
	print(EnumModifiedChain.SMALL, EnumRemovedChain.SMALL)
