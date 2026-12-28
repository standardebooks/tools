"""
This module implements the `se version` command.
"""
from importlib.metadata import Distribution
import json

import se

def version() -> int:
	"""
	Entry point for `se version`.
	"""

	# This API is discussed in https://github.com/pypa/setuptools/issues/4186.
	pkg_is_editable = Distribution.from_name("standardebooks").origin.dir_info.editable

	se_version = f"{se.VERSION}"
	if pkg_is_editable:
		se_version += ", editable"

	print(se_version)
	return 0
