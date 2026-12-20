#!/usr/bin/env python3
"""
Defines various package-level constants and helper functions.
"""

import argparse
import functools
import os
import sys
from pathlib import Path
from typing import TYPE_CHECKING, IO, TextIO

from rich.theme import Theme
import regex

if TYPE_CHECKING:
	from rich.console import Console
	from rich.text import Text
	from se.easy_xml import EasyXmlTree
	from se.se_epub_build import BuildMessage # Import under type checking guard to prevent circular import error.


VERSION = "4.1.1"
MINIMUM_REQUIRED_JAVA_VERSION = 17
MESSAGE_INDENT = "    "
COLOR_OUTPUT = False
UNICODE_BOM = "\ufeff"
NO_BREAK_SPACE = "\u00a0"
WORD_JOINER = "\u2060"
HAIR_SPACE = "\u200a"
ZERO_WIDTH_SPACE = "\ufeff"
SHY_HYPHEN = "\u00ad"
FUNCTION_APPLICATION = "\u2061"
NO_BREAK_HYPHEN = "\u2011"
COMBINING_VERTICAL_LINE_ABOVE = "\u030d"
COMBINING_ACUTE_ACCENT = "\u0301"
INVISIBLE_TIMES = "\u2062"
PSEUDO_CLASSES_TO_SIMPLIFY = [":has", ":first-child", ":only-child", ":last-child", ":nth-child", ":nth-last-child", ":first-of-type", ":only-of-type", ":last-of-type", ":nth-of-type", ":nth-last-of-type", ":empty"]
MESSAGE_TYPE_WARNING = 1
MESSAGE_TYPE_ERROR = 2
COVER_HEIGHT = 2100
COVER_WIDTH = 1400
TITLEPAGE_WIDTH = 1400
DEFAULT_CONFIG_VALUES = {
	"/configuration/build/@max-cache-size": "50MB",
	"/configuration/create-draft/@default-email": "",
	"/configuration/@line-column-number-style": "#L$lineC$column",
	"/configuration/@line-number-style": "#L$line"
}
RICH_THEME = Theme({
	"command": "pale_green3",
	"subcommand": "pale_green3",
	"branch": "sandy_brown",
	"xhtml": "indian_red",
	"xml": "indian_red",
	"val": "pale_green3",
	"attr": "plum3",
	"class": "plum3",
	"path": "bold steel_blue3",
	"url": "bold steel_blue3",
	"error": "indian_red",
	"warning": "sandy_brown",
	"queued": "gray69",
	"running": "steel_blue3",
	"finished": "pale_green3",
	"text": "sandy_brown",
	"css": "steel_blue3",
	"css-property": "plum3",
	"css-selector": "indian_red",
	"email": "plum3",
	"flag": "steel_blue3",
	"header": "bold pale_green3",
	"hint": "italic",
	"parameter": "cadet_blue",
	"user": "plum3",
	"dim": "gray69"
})

class SeException(Exception):
	""" Wrapper class for SE exceptions """

	code = 0

# Note that we skip error codes 1 and 2 as they have special meanings: <http://www.tldp.org/LDP/abs/html/exitcodes.html>.

class InvalidXhtmlException(SeException):
	""" Invalid XHTML """
	code = 3

class InvalidEncodingException(SeException):
	""" Invalid encoding """
	code = 4

class MissingDependencyException(SeException):
	""" Missing dependency """
	code = 5

class InvalidInputException(SeException):
	""" Invalid input """
	code = 6

class FileExistsException(SeException):
	""" File exists """
	code = 7

class InvalidFileException(SeException):
	""" Invalid file """
	code = 8

class InvalidLanguageException(SeException):
	""" Invalid language """
	code = 9

class InvalidSeEbookException(SeException):
	""" Invalid SE ebook """
	code = 10

class InvalidArgumentsException(SeException):
	""" Invalid arguments """
	code = 11

class RemoteCommandErrorException(SeException):
	""" Error in remote command """
	code = 12

class LintFailedException(SeException):
	""" Lint failed """
	code = 13

class InvalidCssException(SeException):
	""" Invalid CSS """
	code = 14

class InvalidSvgException(SeException):
	""" Invalid SVG """
	code = 15

class InvalidXmlException(SeException):
	""" Invalid XHTML """
	code = 16

class BuildFailedException(SeException):
	""" Build failed """
	code = 17

	def __init__(self, message: str, messages: list['BuildMessage'] | None = None):
		super().__init__(message)
		self.messages = messages if messages else []

class NoResults(SeException):
	""" Invalid XHTML """
	code = 18

class NotImplementedException(SeException):
	""" Function not implemented """
	code = 19

def read_utf8[T: (str, bytes)](file: IO[T]) -> T:
	"""
	Read a text or XML file, rejecting invalid UTF-8 before returning its contents.
	"""

	try:
		contents = file.read()
		if isinstance(contents, bytes):
			contents.decode("utf-8")
		return contents
	except UnicodeDecodeError as ex:
		filename = Path(file.name).resolve()
		raise InvalidEncodingException(f"File is not UTF-8: [path][link=file://{filename}]{filename}[/][/].") from ex

def convert_directory_line_endings(directory: Path, to_windows: bool) -> None:
	"""
	Convert all UTF-8 files in a directory to or from Windows-style line endings.
	"""

	for file_path in directory.glob("**/*"):
		if file_path.is_file():
			try:
				file_bytes = file_path.read_bytes()
				file_contents = file_bytes.decode("utf-8")
				file_contents = file_contents.replace("\r\n", "\n").replace("\r", "\n")

				if to_windows:
					file_contents = file_contents.replace("\n", "\r\n")

				normalized_file_bytes = file_contents.encode("utf-8")
				if normalized_file_bytes != file_bytes:
					file_path.write_bytes(normalized_file_bytes)
			except UnicodeDecodeError:
				pass

def strip_bom(string: str) -> str:
	"""
	Remove the Unicode Byte Order Mark from a string.

	INPUTS
	string: A Unicode string.

	OUTPUTS
	The input string with the Byte Order Mark removed.
	"""

	if string.startswith(UNICODE_BOM):
		string = string[1:]

	return string

def abspath_relative_to(relative_path: Path, relative_to: Path) -> Path:
	"""
	Given a relative path, calculate its absolute path relative to another path.
	"""

	if relative_to.is_dir():
		parent = relative_to
	else:
		parent = relative_to.parent

	return (parent / relative_path).resolve()

def init_console() -> Console:
	"""
	Initialize a `rich.Console` object.
	"""

	from rich.console import Console # pylint: disable=import-outside-toplevel

	return Console(highlight=False, theme=RICH_THEME, soft_wrap=True, force_terminal=should_output_color())

def highlight_xml(text: str) -> Text:
	"""
	Syntax highlight XML using the Standard Ebooks theme.
	"""

	from pygments import lex # pylint: disable=import-outside-toplevel
	from pygments.lexers import find_lexer_class_by_name # pylint: disable=import-outside-toplevel
	from pygments.token import Comment, Error, Name, String # pylint: disable=import-outside-toplevel
	from rich.text import Text # pylint: disable=import-outside-toplevel

	output = Text()
	for token_type, token_text in lex(text, find_lexer_class_by_name("xml")(ensurenl=False)):
		style: str | None = None
		if token_type in Comment:
			style = "dim"
		elif token_type in Name.Tag:
			style = "xhtml"
		elif token_type in Name.Attribute or token_type in Name.Entity:
			style = "attr"
		elif token_type in String:
			style = "val"
		elif token_type in Error:
			style = "bold error"

		output.append(token_text, style=style)

	return output

def highlight_css(text: str) -> Text:
	"""
	Syntax highlight CSS using the Standard Ebooks theme.
	"""
	from pygments import lex # pylint: disable=import-outside-toplevel
	from pygments.lexers import find_lexer_class_by_name # pylint: disable=import-outside-toplevel
	from pygments.token import Comment, Error, Keyword, Literal, Name # pylint: disable=import-outside-toplevel
	from rich.text import Text # pylint: disable=import-outside-toplevel
	from se.css_constants import CSS_BLOCK_ELEMENTS, CSS_PROPERTIES # pylint: disable=import-outside-toplevel

	# Pygments treats isolated CSS properties and keyword values as element selectors, so classify these fragments using the toolset’s supported property and element lists.
	fragment = text.strip()
	if fragment in CSS_PROPERTIES:
		return Text().append(text, style="attr")
	if regex.fullmatch(r"[a-z-]+", fragment) and fragment not in CSS_BLOCK_ELEMENTS:
		return Text().append(text, style="val")

	# Place declaration-list fragments in a dummy rule so that Pygments doesn't interpret property names and values as selectors.
	css = text
	content_start = 0
	content_end = len(text)
	if "{" not in text and regex.search(r"(?:^|;)\s*[-a-z]+\s*:", text):
		css = "*{" + text + "}"
		content_start = 2
		content_end += content_start

	output = Text()
	position = 0
	for token_type, token_text in lex(css, find_lexer_class_by_name("css")(ensurenl=False)):
		token_start = position
		token_end = token_start + len(token_text)
		position = token_end
		if token_end <= content_start or token_start >= content_end:
			continue
		token_text = token_text[max(content_start - token_start, 0):len(token_text) - max(token_end - content_end, 0)]

		style: str | None = "css"
		if token_type in Comment:
			style = "dim"
		elif token_type in Name.Tag:
			style = "xhtml"
		elif token_type in Name.Class or token_type in Name.Decorator:
			style = "class"
		elif token_type in Name.Attribute or token_type == Keyword:
			style = "attr"
		elif token_type in Literal or token_type in Keyword.Type or token_type in Keyword.Constant or token_type in Name:
			style = "val"
		elif token_type in Error:
			style = "bold error"

		output.append(token_text, style=style)

	return output

def highlight_css_selector(text: str) -> Text:
	"""
	Syntax highlight a CSS selector using the Standard Ebooks theme.
	"""

	from pygments import lex # pylint: disable=import-outside-toplevel
	from pygments.lexers import find_lexer_class_by_name # pylint: disable=import-outside-toplevel
	from pygments.token import Comment, Error, Literal, Name # pylint: disable=import-outside-toplevel
	from rich.text import Text # pylint: disable=import-outside-toplevel

	output = Text()
	in_attribute_selector = False
	for token_type, token_text in lex(text, find_lexer_class_by_name("css")(ensurenl=False)):
		if token_text == "[":
			in_attribute_selector = True

		style: str | None = "css"
		if token_type in Comment:
			style = "dim"
		elif token_type in Name.Class or token_type in Name.Decorator or token_type in Name.Namespace:
			style = "class"
		elif token_type in Name.Tag:
			style = "attr" if in_attribute_selector else "xhtml"
		elif token_type in Literal:
			style = "val"
		elif token_type in Error:
			style = "bold error"

		output.append(token_text, style=style)

		if token_text == "]":
			in_attribute_selector = False

	return output

def get_cache_directory() -> Path:
	"""
	Return the Standard Ebooks cache directory for this local machine.
	"""

	if os.environ.get("XDG_CACHE_HOME"):
		return Path(os.environ["XDG_CACHE_HOME"]) / "se"

	if sys.platform == "win32":
		if os.environ.get("LOCALAPPDATA"):
			return Path(os.environ["LOCALAPPDATA"]) / "se"

		return Path.home() / "AppData" / "Local" / "se"

	if sys.platform == "darwin":
		return Path.home() / "Library" / "Caches" / "se"

	return Path.home() / ".cache" / "se"

def get_config_directory() -> Path:
	"""
	Return the Standard Ebooks config directory for this local machine.
	"""

	if os.environ.get("XDG_CONFIG_HOME"):
		return Path(os.environ["XDG_CONFIG_HOME"]) / "se"

	if sys.platform == "win32":
		if os.environ.get("APPDATA"):
			return Path(os.environ["APPDATA"]) / "se"

		return Path.home() / "AppData" / "Roaming" / "se"

	if sys.platform == "darwin":
		return Path.home() / "Library" / "Application Support" / "se"

	return Path.home() / ".config" / "se"

def get_config_file() -> Path:
	"""
	Return the Standard Ebooks config file path for this local machine.
	"""
	return get_config_directory() / "configuration.xml"

@functools.cache
def _get_config_dom() -> EasyXmlTree | None:
	"""
	Return the cached local configuration DOM, if one exists and is readable.
	"""

	config_file_path = get_config_file()

	try:
		with open(config_file_path, "rb") as file:
			from se.easy_xml import EasyXmlTree # pylint: disable=import-outside-toplevel

			return EasyXmlTree(read_utf8(file))
	except (OSError, InvalidXmlException):
		return None

def get_config_value(key: str) -> str:
	"""
	Return the configured value for a Standard Ebooks tool setting.
	"""

	default_value = DEFAULT_CONFIG_VALUES.get(key, "")
	config_dom = _get_config_dom()
	if config_dom is None:
		return default_value

	config_values = config_dom.xpath(key, str)

	if not config_values:
		return default_value

	return config_values[0].strip()

def get_config_attributes(key: str) -> dict[str, str]:
	"""
	Return the configured attributes for a Standard Ebooks tool setting.
	"""

	config_dom = _get_config_dom()
	if config_dom is None:
		return {}

	config_nodes = config_dom.xpath(key)
	if not config_nodes:
		return {}

	return {str(name): value.strip() for name, value in config_nodes[0].lxml_element.attrib.items()}

def format_line_number(line_number: int, column_number: int | None = None) -> str:
	"""
	Format a line number and optional column number according to the configured styles.
	"""

	if column_number is None:
		return get_config_value("/configuration/@line-number-style").replace("$line", str(line_number))

	return get_config_value("/configuration/@line-column-number-style").replace("$line", str(line_number)).replace("$column", str(column_number))

def parse_size_string(size_string: str) -> int:
	"""
	Parse a size string, like `30MB`, into bytes.
	"""

	size_string = size_string.strip()

	size_units = {
		"KB": 1024,
		"MB": 1024 ** 2,
		"GB": 1024 ** 3,
		"TB": 1024 ** 4
	}

	if size_string == "":
		return 0

	match = regex.fullmatch(r"(\d+(?:\.\d+)?)(KB|MB|GB|TB)", size_string, flags=regex.IGNORECASE)

	if not match:
		raise InvalidArgumentsException(f"Invalid value: [val]{size_string}[/].")

	return int(float(match.group(1)) * size_units[match.group(2).upper()])

def get_directory_size(directory: Path) -> int:
	"""
	Return the total size, in bytes, of all files contained in a directory.
	"""

	total_size = 0

	try:
		for path in directory.rglob("*"):
			try:
				if path.is_file():
					total_size += path.stat().st_size
			except OSError:
				pass
	except OSError:
		pass

	return total_size

def is_no_color_set() -> bool:
	"""
	Return whether color output has been disabled by the NO_COLOR environmental variable.
	"""

	return os.environ.get("NO_COLOR", "") != ""

def should_output_color(output_file: TextIO = sys.stdout) -> bool:
	"""
	Return whether output should include color markup.
	"""

	# If we set the `NO_COLOR` environmental variable, then don't output color.
	if is_no_color_set():
		return False

	# If we invoked this with `se --color`, then output color.
	if COLOR_OUTPUT and not is_no_color_set():
		return True

	# Otherwise, if we're an interactive session, or called from `parallel`, output color.
	return output_file.isatty() or bool(is_called_from_parallel(return_none=False))

def prep_output(message: str, plain_output: bool = False) -> str:
	"""
	Return a message formatted for the chosen output style, i.e., color or plain.
	"""

	if plain_output or not should_output_color():
		replacement = "" if COLOR_OUTPUT else "`"
		message = regex.sub(r"\[/?hint\]", "", message)
		# Replace color markup with the configured plain-text marker.
		message = regex.sub(r"\[(?:/|xhtml|xml|val|attr|css|css-property|css-selector|val|class|path|url|text|link|command|branch|email|flag|header|parameter|user)(?:=[^\]]*?)*\]", replacement, message)
		if replacement:
			message = regex.sub(r"`+", "`", message)

	return message

def print_error(message: SeException | str, verbose: bool = False, is_warning: bool = False, plain_output: bool = False) -> None:
	"""
	Helper function to print a colored error message to the console.

	Allowed BBCode tags:
	[link=foo]bar[/] - Hyperlink
	[xml] - XML, usually a tag
	[xhtml] - XHTML, usually a tag
	[attr] - A lone XHTML attribute name (without `="foo"`)
	[val] - A lone XHTML attribute value (not a class)
	[class] - A lone XHTML class value
	[path] - Filesystem path or glob
	[url] - A URL
	[text] - Non-semantic text that requires color
	[command] - A command
	[branch] - A git branch
	[email] - An email address
	[flag] - A command-line flag
	[header] - A header
	[parameter] - A command-line parameter
	[user] - A username
	"""

	from rich.console import Console # pylint: disable=import-outside-toplevel

	label = "Error" if not is_warning else "Warning"
	bg_color = "red" if not is_warning else "yellow"

	# We have to print to `stdout` in case we're called from GNU Parallel, otherwise weird newline issues occur.
	# This no longer works with Rich because it can't (yet) output to `stderr`.
	output_file = sys.stderr if not is_warning and not is_called_from_parallel() else sys.stdout

	message = str(message)

	if verbose:
		message = str(message).replace("\n", f"\n{MESSAGE_INDENT}")

	if not should_output_color(output_file):
		plain_output = True

	console = Console(file=output_file, highlight=False, theme=RICH_THEME, force_terminal=should_output_color(output_file), soft_wrap=True) # Syntax highlighting will do weird things when printing paths; `force_terminal` prints colors when called from GNU Parallel.

	if plain_output:
		# Replace color markup with ```.
		message = prep_output(message, True)
		console.print(f"{MESSAGE_INDENT if verbose else ""}[{label}] {message}")
	else:
		console.print(f"{MESSAGE_INDENT if verbose else ""}[white on {bg_color} bold] {label} [/] {message}")

def is_positive_integer(value: str) -> int:
	"""
	Helper function for argparse.

	Raise an exception if value is not a positive integer.
	"""

	try:
		int_value = int(value)
		if int_value <= 0:
			raise argparse.ArgumentTypeError(f"{value} is not a positive integer")
	except Exception as ex:
		raise argparse.ArgumentTypeError(f"{value} is not a positive integer") from ex

	return int_value

def get_target_filenames(targets: list[str]|list[Path], allowed_extensions: tuple[str, ...] | str, sort_results: bool = True) -> list[Path]:
	"""
	Helper function to convert a list of filenames or directories into a list of filenames based on some parameters.

	allowed_extensions is only applied on targets that are directories.

	INPUTS
	targets: A list of filenames or directories.
	allowed_extensions: A tuple containing a series of allowed filename extensions; extensions must begin with `.`.
	sort_results: Whether to naturally sort the returned filenames.

	OUTPUTS
	A deduplicated list of file paths and filenames contained in the target list.
	"""

	target_xhtml_filenames: set[Path] = set()

	if isinstance(allowed_extensions, str):
		allowed_extensions = (allowed_extensions,)

	for target in targets:
		target = Path(target).resolve()

		if target.is_dir():
			# We use `os.walk()` and not `Path.glob()` so that we can ignore `.git` and its children.
			for root, directories, filenames in os.walk(target):
				if ".git" in directories:
					directories.remove(".git")

				for filename in filenames:
					file_path = Path(root) / Path(filename)
					if file_path.suffix in allowed_extensions:
						target_xhtml_filenames.add(file_path)
		else:
			# If we're looking at an actual file, just add it regardless of whether it's ignored.
			target_xhtml_filenames.add(target)

	# Sorting the combined results also orders filenames within each directory.
	if sort_results:
		from natsort import natsorted, ns # pylint: disable=import-outside-toplevel

		return natsorted(list(target_xhtml_filenames), key=str, alg=ns.PATH)

	return list(target_xhtml_filenames)

def is_called_from_parallel(return_none:bool=True) -> bool | None:
	"""
	Decide if we're being called from GNU parallel.

	This is good to know in case we want to tweak some output.

	This is almost always passed directly to the `force_terminal` option of `rich.console()`, meaning that `None` means "guess terminal status" and `False` means "no colors at all".

	We typically want to guess, so this returns `None` by default if not called from Parallel.

	To return `False` in that case, pass `return_none=False`.
	"""

	import psutil # pylint: disable=import-outside-toplevel

	try:
		for line in psutil.Process(psutil.Process().ppid()).cmdline():
			if regex.search(fr"{os.sep}parallel$", line):
				return True
	except Exception:
		# If we can't figure it out, don't worry about it.
		pass

	return None if return_none else False

def get_dom_if_not_ignored(xhtml: str, ignored_types: list[str] | None = None) -> tuple[bool, None | EasyXmlTree]:
	"""
	Given a string of XHTML, return a DOM tree *only if* the DOM does not contain a top-level `<section>` element with any of the passed semantics.

	Pass an empty list to `ignored_types` to ignore nothing.

	Pass `None` to `ignored_types` to ignore a default set of SE files.

	RETURNS
	A tuple of (is_ignored, dom)
	If the file is ignored, `is_ignored` will be `True`.
	If the DOM couldn't be created (for example it is invalid XML) then the DOM part of the tuple will be `None`.
	"""

	from se.easy_xml import EasyXmlTree # pylint: disable=import-outside-toplevel

	is_ignored = False
	ignored_regex = None
	dom = None

	try:
		dom = EasyXmlTree(xhtml)
	except Exception:
		return (False, None)

	# Ignore some SE files.
	# Default ignore list.
	if ignored_types is None:
		ignored_regex = "(colophon|titlepage|imprint|copyright-page|halftitlepage|toc|loi)"

	elif len(ignored_types) > 0:
		ignored_regex = "("
		for item in ignored_types:
			ignored_regex = f"{ignored_regex}{regex.escape(item)}|"

		ignored_regex = ignored_regex.rstrip("|") + ")"

	if ignored_regex:
		if dom.xpath(f"/html[re:test(@epub:prefix, '[\\s\\b]se:[\\s\\b]')]/body/*[(name() = 'section' or name() = 'nav') and re:test(@epub:type, '\\b{ignored_regex}\\b')]"):
			is_ignored = True

	return (is_ignored, dom)
