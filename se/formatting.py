#!/usr/bin/env python3
"""
Defines functions useful for formatting code or text according to SE standards, for calculating
several text-level statistics like reading ease, and for adding semantics.
"""

from copy import deepcopy
from datetime import datetime
import html.entities
import math
import string
import unicodedata
from urllib.parse import quote
from pathlib import Path
from typing import cast

from collections import defaultdict
import regex
import roman
import tinycss2
from lxml import etree
from natsort import natsorted
from tinycss2.ast import AtRule, Comment, Declaration, DimensionToken, HashToken, LiteralToken, Node, IdentToken, NumberToken, FunctionBlock, ParenthesesBlock, PercentageToken, QualifiedRule, SquareBracketsBlock, StringToken, URLToken, WhitespaceToken, ParseError
from titlecase import titlecase as pip_titlecase
from unidecode import unidecode

import se
import se.easy_xml
from se.easy_xml import EasyXmlTree, EasyXmlElement


# This list of phrasing elements is not intended to be exhaustive. The list is only used to resolve the uncommon situation where there is no plain text in a paragraph. The `<span>` and `<br>` elements are explicitly omitted because of how they are used in poetry formatting, which differs from the normal formatting.
PHRASING_TAGS = [
	"{http://www.w3.org/1999/xhtml}a",
	"{http://www.w3.org/1999/xhtml}abbr",
	"{http://www.w3.org/1999/xhtml}b",
	"{http://www.w3.org/1999/xhtml}cite",
	"{http://www.w3.org/1999/xhtml}em",
	"{http://www.w3.org/1999/xhtml}i",
	"{http://www.w3.org/1999/xhtml}strong",
]

# When converting selectors to class names, use these words to form legal CSS class names instead of the characters, which are illegal in CSS class names.
SELECTOR_REPLACEMENTS = {
				"(n-": "-n-minus-",
				"(-n": "-minus-n-",
				"+": "-plus-",
				":": "-",
				"(": "-",
				")": "",
				"[": "",
				"]": "",
				"~=": "-contains-word-",
				"|=": "-equals-or-begins-with-",
				"^=": "-starts-with-",
				"$=": "-ends-with-",
				"*=": "-contains-",
				"\"": "",
				# The next items must be last to prevent them from stepping on the previous replacements.
				"=": "-equals-",
				"|": "-",
			}

def _is_roman(numeral: str) -> bool:
	numeral = regex.sub(r"(st|[nr]d|th)$", "", numeral)

	# `j` may be used as fancy terminal lowercase `i` in lowercase roman numerals.
	numeral = regex.sub(r"([a-z])+j", r"\1i", numeral)

	if regex.search(r"[\p{Uppercase_Letter}]", numeral) and regex.search(r"[\p{Lowercase_letter}]", numeral):
		return False

	try:
		roman.fromRoman(numeral.upper())
	except roman.InvalidRomanNumeralError:
		return False

	return True

def semanticate(xhtml: str) -> str:
	"""
	Add semantics to well-formed XHTML

	INPUTS
	xhtml: A string of well-formed XHTML

	OUTPUTS
	A string of XHTML with semantics added.
	"""

	# Some common abbreviations.
	xhtml = regex.sub(r"(?<!(?:\.|\B|\<abbr[^>]*?\>))(\L<titles>\.)", r"""<abbr epub:type="z3998:name-title">\1</abbr>""", xhtml, titles=[
		"Capt",
		"Col",
		"Dr",
		"Drs",
		"Esq",
		"Fr",
		"Hon",
		"Lieut",
		"Lt",
		"MM",
		"Mdlle",
		"Messers",
		"Messrs",
		"Mlle",
		"Mlles",
		"Mme",
		"Mmes",
		"Mon",
		"Mr",
		"Mrs",
		"Ms",
		"Prof",
		"Pvt",
		"Rev",
	])
	# Treat `M.` as Monsieur when it precedes a name, but is not itself preceded by a capitalized word, or the words `an`, `letter`, or `the`, or an initial (which suggests the `M.` is a personal name).
	xhtml = regex.sub(r"(?<!\b(?:\p{Uppercase_Letter}\p{Lowercase_Letter}*|an|letter|the| [A-Z]\.) )(?<!(?:\.|\B|\<abbr[^>]*?\>))(M\.)(?= (?:\p{Uppercase_Letter}\p{Lowercase_Letter}|(?:le|la|de|des|von|van)\b))", r"""<abbr epub:type="z3998:name-title">\1</abbr>""", xhtml)
	# Only add name-title to St. if it appears to be an abbreviation for Saint, i.e. has a following no-break space added by typogrify.
	xhtml = regex.sub(fr"(?<!\.|\B)(St\.)(?={se.NO_BREAK_SPACE})", r"""<abbr epub:type="z3998:name-title">St.</abbr>""", xhtml)
	xhtml = regex.sub(r"(?<!(?:\.|\B|\<abbr[^>]*?\>))(M\.?P\.?|H\.?M\.?S\.?|S\.?S\.?|N\.?B\.?|W\.?C\.?|I\.?O\.?U\.?)(?!\B)", lambda result: """<abbr epub:type="z3998:initialism">""" + regex.sub(r"([A-Z])", r"\1.", result.group(1).replace(".", "")) + "</abbr>", xhtml)
	xhtml = regex.sub(r"(?<!(?:\.|\B|\<abbr[^>]*?\>))(R\.?A\.?|M\.?A\.?|M\.?D\.?|K\.?C\.?|Q\.?C\.?)(?!\B)", lambda result: """<abbr epub:type="z3998:initialism z3998:name-title">""" + regex.sub(r"([A-Z])", r"\1.", result.group(1).replace(".", "")) + "</abbr>", xhtml)
	xhtml = regex.sub(r"(?<!(?:\.|\B|\<abbr[^>]*?\>))U\.?S\.?A\.?(?!\b)", r"""<abbr epub:type="z3998:initialism z3998:place">U.S.A.</abbr>""", xhtml)
	xhtml = regex.sub(r"(?<!(?:\.|\B|\<abbr[^>]*?\>))([NESW]\.?[NESW](?:\.?[NESW])?(?:\.|(?=\b)))", lambda result: """<abbr epub:type="se:compass">""" + regex.sub(r"([A-Z])", r"\1.", result.group(1).replace(".", "")) + "</abbr>", xhtml)
	xhtml = regex.sub(r"(?<!(?:\.|\B|\<abbr[^>]*?\>))(Bros\.|Mt\.|Jr\.|etc\.|ed\.)", r"<abbr>\1</abbr>", xhtml)
	xhtml = regex.sub(r"(?<!(?:\.|\B|\<abbr[^>]*?\>))([Vv])ol(s?)\.", r"<abbr>\1ol\2.</abbr>", xhtml)
	xhtml = regex.sub(r"(?<!(?:\.|\B|\<abbr[^>]*?\>))([Cc])hap\. ([0-9])", r"<abbr>\1hap.</abbr> \2", xhtml) # The number allows us to avoid phrases like `Hello, old chap.`.
	xhtml = regex.sub(r"(?<!(?:\.|\B|\<abbr[^>]*?\>)|\.)(P\.(?:P\.)?S\.(?:S\.)?\B)", r"""<abbr epub:type="z3998:initialism">\1</abbr>""", xhtml)
	xhtml = regex.sub(r"(?<!(?:\.|\B|\<abbr[^>]*?\>))(Co\.|Inc\.|Ltd\.|St\.)", r"<abbr>\1</abbr>", xhtml)
	xhtml = regex.sub(r"(?<!(?:\.|\B|\<abbr[^>]*?\>))([Gg])ov\.", r"<abbr>\1ov.</abbr>", xhtml)
	xhtml = regex.sub(r"(?<!(?:\.|\B|\<abbr[^>]*?\>))MS(S?)\.", r"""<abbr>MS\1.</abbr>""", xhtml)
	xhtml = regex.sub(r"(?<!(?:\.|\B|\<abbr[^>]*?\>))([Vv])iz\.", r"<abbr>\1iz.</abbr>", xhtml)
	xhtml = regex.sub(r"(?<!(?:\.|\B|\<abbr[^>]*?\>))inst\.", r"""<abbr xml:lang="la">inst.</abbr>""", xhtml) # `inst.` is short for `instante mense` but it is not italicized.
	xhtml = regex.sub(r"(?<!(?:\.|\B|\<abbr[^>]*?\>))([Cc])f\.", r"<abbr>\1f.</abbr>", xhtml)
	xhtml = regex.sub(r"(?<!(?:\.|\B|\<abbr[^>]*?\>))(Jan\.|Feb\.|Mar\.|Apr\.|Jun\.|Jul\.|Aug\.|Sep\.|Sept\.|Oct\.|Nov\.|Dec\.)", r"<abbr>\1</abbr>", xhtml)
	xhtml = regex.sub(r"(?<!(?:\.|\B|\<abbr[^>]*?\>))No(s?)\.(\s+[0-9]+)", r"<abbr>No\1.</abbr>\2", xhtml)
	xhtml = regex.sub(r"(?<!(?:\.|\B|\<abbr[^>]*?\>))([Vv])s\.", r"<abbr>\1s.</abbr>", xhtml)
	xhtml = regex.sub(r"(?<!(?:\.|\B|\<abbr[^>]*?\>))([Ff])f\.", r"<abbr>\1f.</abbr>", xhtml) # `ff.` typically used in footnotes, means `and following`.
	xhtml = regex.sub(r"(?<!(?:\.|\B|\<abbr[^>]*?\>))([Ll])ib\.", r"<abbr>\1ib.</abbr>", xhtml) # `Lib.` = `Liber` = `Book`.
	xhtml = regex.sub(r"(?<!(?:\.|\B|\<abbr[^>]*?\>))([Ii])\.e\.", r"""<abbr epub:type="z3998:initialism">\1.e.</abbr>""", xhtml)
	xhtml = regex.sub(r"(?<!(?:\.|\B|\<abbr[^>]*?\>))([Ee])\.g\.", r"""<abbr epub:type="z3998:initialism">\1.g.</abbr>""", xhtml)
	xhtml = regex.sub(r"(?<!(?:\.|\B|\<abbr[^>]*?\>))Ph\.?\s*D\.?", r"""<abbr epub:type="z3998:name-title">Ph. D.</abbr>""", xhtml)
	xhtml = regex.sub(r"(?<!(?:\.|\B|\<abbr[^>]*?\>))\b([1-4]D)\b", r"""<abbr epub:type="z3998:initialism">\1</abbr>""", xhtml)
	xhtml = regex.sub(r"(?<!(?:\.|\B|\<abbr[^>]*?\>))(Thos\.|Jas\.|Chas\.|Wm\.)", r"""<abbr epub:type="z3998:given-name">\1</abbr>""", xhtml)
	xhtml = regex.sub(r"(?<!(?:\.|\B|\<abbr[^>]*?\>))([ap])\.\s?m\.", r"<abbr>\1.m.</abbr>", xhtml)
	xhtml = regex.sub(r"(?<!(?:\.|\B|\<abbr[^>]*?\>))(4to|8vo|12mo|16mo|18mo|32mo|48mo|64mo)(?:\.(\s+\p{Lowercase_Letter}))?", r"<abbr>\1</abbr>\2", xhtml) # Book sizes.
	xhtml = regex.sub(r"(?<!(?:\.|\B|\<abbr[^>]*?\>))([0-9]{1,2})\s?[Aa]\.?\s?[Mm](?:\.|\b)", r"\1 <abbr>a.m.</abbr>", xhtml)
	xhtml = regex.sub(r"(?<!(?:\.|\B|\<abbr[^>]*?\>))([0-9]{1,2})\s?[Pp]\.?\s?[Mm](?:\.|\b)", r"\1 <abbr>p.m.</abbr>", xhtml)
	# This should be placed after the am/pm test, to prevent tagging just the `p.` in `p. m.`.
	xhtml = regex.sub(r"(?<!(?:\.|\B|\<abbr[^>]*?\>))p(p?)\.([\s0-9])", r"<abbr>p\1.</abbr>\2", xhtml)
	# Keep a period after `TV` that terminates a clause.
	xhtml = regex.sub(r"(?<!(?:\.|\B|\<abbr[^>]*?\>))T\.?V\.([”’]?</p>|\s+[“‘]?[\p{Uppercase_Letter}])", r"""<abbr epub:type="z3998:initialism">TV</abbr>.\1""", xhtml)
	# Otherwise, get rid of any periods in `TV`.
	xhtml = regex.sub(r"(?<!(?:\.|\B|\<abbr[^>]*?\>))(?:TV\b|T\.V\.\B)", r"""<abbr epub:type="z3998:initialism">TV</abbr>""", xhtml)
	# Keep a period after `AD`/`BC` that terminates a clause.
	xhtml = regex.sub(r"(?<!(?:\.|\B|\<abbr[^>]*?\>))A\.?D\.([”’]?</p>|\s+[“‘]?[\p{Uppercase_Letter}])", r"""<abbr epub:type="se:era z3998:initialism">AD</abbr>.\1""", xhtml)
	xhtml = regex.sub(r"(?<!(?:\.|\B|\<abbr[^>]*?\>))B\.?C\.([”’]?</p>|\s+[“‘]?[\p{Uppercase_Letter}])", r"""<abbr epub:type="se:era z3998:initialism">BC</abbr>.\1""", xhtml)
	# Otherwise, get rid of any periods in `AD`/`BC`.
	xhtml = regex.sub(r"(?<!(?:\.|\B|\<abbr[^>]*?\>))(?:AD\b|A\.D\.\B)", r"""<abbr epub:type="se:era z3998:initialism">AD</abbr>""", xhtml)
	xhtml = regex.sub(r"(?<!(?:\.|\B|\<abbr[^>]*?\>))(?:BC\b|B\.C\.\B)", r"""<abbr epub:type="se:era z3998:initialism">BC</abbr>""", xhtml)

	# Wrap £sd shorthand.
	xhtml = regex.sub(r"([0-9½¼¾⅙⅚⅛⅜⅝⅞]+)([sd]\.)", r"\1<abbr>\2</abbr>", xhtml)

	# Add `eoc` (End Of Clause) class.
	xhtml = regex.sub(r"<abbr>etc\.</abbr>([”’]?(?:</p>|\s+[“‘]?[\p{Uppercase_Letter}]))", r"""<abbr class="eoc">etc.</abbr>\1""", xhtml)
	xhtml = regex.sub(r"""<abbr( epub:type="[^"]+")?>([^<]+\.)</abbr>([”’]?</p>)""", r"""<abbr class="eoc"\1>\2</abbr>\3""", xhtml)

	# First, get valid roman numerals containing the characters `IXV`; exclude `I`s, any that look like they've already been tagged or are in a tag, and any followed by a dash, to prevent false positives like `x-ray` or `v-shaped`.
	xhtml = regex.sub(r"(?<![<>/\"])\b(?=[IXV]+)(?:st\b|[nr]\b|th\b)?(?!I\b)((?:X{0,3})(?:I[XV]|V?I{0,3}J?))(\b|st\b|[nr]d\b|th\b)(?![\w’-])", lambda result: fr"""<span epub:type="z3998:roman">{result.group(1)}</span>{result.group(2) or ""}""" if _is_roman(result.group(1)) else result.group(1), xhtml, flags=regex.IGNORECASE)

	# Wrap all remaining valid roman numerals that are at least two characters; single characters containing `CDLM` cause too many false-positives. Also exclude `MI`, `DI` and `MIX`, as they are more likely to be Italian and English words, respectively. Numerals must not be preceded by `:`, which would be a namespace like `<m:ci>`.
	xhtml = regex.sub(r"(?<![>:])(?<!</?)\b(?=[CDILMVX]{2,})(?!MI\b|DI\b|MIX\b)(M{0,4}(?:C[MD]|D?C{0,3})(?:X[CL]|L?X{0,3})(?:I[XV]|V?I{0,3}J?))\b(?![\w’>-])", lambda result: fr"""<span epub:type="z3998:roman">{result.group(1)}</span>""" if _is_roman(result.group(1)) else result.group(1), xhtml, flags=regex.IGNORECASE)

	# We can assume a lowercase `i` is always a Roman numeral unless followed by `’` or `-` (hyphen minus) or `‑` (non-breaking hyphen).
	xhtml = regex.sub(r"""([^\p{Letter}<>/\"])i\b(?![’‑-])(?![^<>]+>)""", r"""\1<span epub:type="z3998:roman">i</span>""", xhtml)

	# Fix obscured names starting with `I`, `V`, or `X`.
	xhtml = regex.sub(fr"""<span epub:type="z3998:roman">([IVX])</span>{se.WORD_JOINER}⸺""", fr"""\1{se.WORD_JOINER}⸺""", xhtml)

	# Add abbreviations around some SI measurements.
	xhtml = regex.sub(r"([0-9]+)\s*([cmk][mgl])\b", fr"\1{se.NO_BREAK_SPACE}<abbr>\2</abbr>", xhtml)

	# Add abbreviations around Imperial measurements.
	xhtml = regex.sub(r"(?<![\$£0-9,])([0-9½¼⅙⅚⅛⅜⅝⅞]+)\s*(ft|yd|yds|mi|pt|qt|gal|oz|lb|lbs)\.?(\W)", fr"\1{se.NO_BREAK_SPACE}<abbr>\2.</abbr>\3", xhtml)

	# Handle `in.` separately to require a period, because with an optional period there are too many false positives.
	xhtml = regex.sub(r"(?<![\$£0-9,])([0-9½¼⅙⅚⅛⅜⅝⅞]+)\s*in\.(\b|[\s,:;!?])", fr"\1{se.NO_BREAK_SPACE}<abbr>in.</abbr>\2", xhtml)

	# Fix some possible errors introduced by the above.
	xhtml = regex.sub(fr"((?:[Nn]o\.|[Nn]umber)\s[0-9]+){se.NO_BREAK_SPACE}<abbr>in\.</abbr>", r"\1 in", xhtml)

	# Tweak some other Imperial measurements.
	xhtml = regex.sub(r"([0-9]+)\s*m\.?p\.?h\.?", fr"\1{se.NO_BREAK_SPACE}<abbr>mph</abbr>", xhtml, flags=regex.IGNORECASE)
	xhtml = regex.sub(r"([0-9]+)\s*h\.?p\.?", fr"\1{se.NO_BREAK_SPACE}<abbr>hp</abbr>", xhtml, flags=regex.IGNORECASE)

	# In the above regexes, we may have introduced HTML into attribute values, for example `<a id="CHAPTER_<span epub:type="z3998:roman">II</span>"/>`.
	# Try to remove those here.
	compiled_regex = regex.compile(r'=\s*"([^"]*)</?[a-z]+[^>]*?>([^"]*)"')
	while regex.search(compiled_regex, xhtml) is not None:
		xhtml = regex.sub(compiled_regex, r'="\1\2"', xhtml)

	dom = se.easy_xml.EasyXmlTree(xhtml)

	is_colophon = len(dom.xpath("/html/body//section[contains(@epub:type, 'colophon')]")) > 0

	# We may have added HTML tags within title tags. Remove those here.
	for node in dom.xpath("/html/head/title"):
		replacement_node = se.easy_xml.EasyXmlElement(f"<title>{escape_xml(node.inner_text())}</title>")
		node.replace_with(replacement_node)

	# We may have added `eoc` classes twice, so remove duplicates here.
	for node in dom.xpath("/html/body//*[re:test(@class, '\\beoc\\seoc\\b')]"):
		node.set_attr("class", regex.sub(r"\beoc\seoc\b", "eoc", node.get_attr("class")))

	# Clean up nesting errors.
	for node in dom.xpath("/html/body//abbr/abbr"):
		node.unwrap()

	for node in dom.xpath("/html/body//blockquote//*[name() = 'header' or name() = 'footer']"):
		node.set_attr("role", "presentation")

	# Add some semantics to abbreviations, but not if we have already specificied a `z3998:` semantic, or if the abbreviation is `M.`, which is likely `Monsieur`, not an initialism.
	for node in dom.xpath("/html/body//abbr[(re:test(., '^([A-Z]\\.)+') or re:test(., '^AD|BC$')) and not(text()='M.') and not(re:test(@epub:type, 'z3998:|se:compass'))]"):
		node.add_attr_value("epub:type", "z3998:initialism")

	for node in dom.xpath("/html/body//abbr[re:test(., '^[A-Z]+$') and not(re:test(@epub:type, 'z3998:(acronym|initialism|place)|se:era'))]"):
		node.add_attr_value("epub:type", "z3998:acronym")

	xhtml = dom.to_string()

	if is_colophon:
		# Try to add year semantics to years in the colophon.

		# Four-digit years.
		xhtml = regex.sub(r"(\b[\d]{4}\b)([\s])", r"<time>\1</time>\2", xhtml)

		# Three-digit years.
		xhtml = regex.sub(r"(\b[\d]{3}\b)([\s])", r"""<time datetime="0\1">\1</time>\2""", xhtml)

		# Undo those changes to three digit BC(E) dates, which are not supported in HTML.
		xhtml = regex.sub(r"<time datetime=\"0[\d]{3}\">([\d]{3})</time>(\s.*>BCE?<)", r"\1\2", xhtml)

	return xhtml

def get_flesch_reading_ease(xhtml: str) -> float:
	"""
	Get the Flesch reading ease of some XHTML.

	INPUTS
	text: A string of XHTML to calculate the reading ease of.

	OUTPUTS
	A float representing the Flesch reading ease of the text.
	"""

	# Add a full stop to sentences that don’t end in punctuation.
	# This is primarily for free-form poetry like Mina Loy’s, where the reading score can end up being extremely low without this.
	xhtml = regex.sub(r"([A-Za-z])(<\/span>\n)*\s*</p>", r"\1.\2</p>", xhtml)

	# Remove HTML tags.
	text = regex.sub(r"<title>.+?</title>", " ", xhtml)
	text = regex.sub(r"<.+?>", " ", text, flags=regex.DOTALL)

	# Remove non-sentence-ending punctuation from source text.
	included_characters = list(string.whitespace) + list(string.digits) + [":", ";", ".", "?", "!"]
	processed_text = regex.sub(r"[—–\n]", " ", text.lower())
	processed_text = "".join(c for c in processed_text if c.isalpha() or c in included_characters).strip()

	# Remove accents.
	processed_text = "".join(c for c in unicodedata.normalize("NFD", processed_text) if unicodedata.category(c) != "Mn")

	# Get word count.
	word_count = get_word_count(processed_text)
	if word_count <= 0:
		word_count = 1

	# Get average sentence length.
	ignore_count = 0
	sentences = regex.split(r" *[\.\?!]['\"\)\]]* *", processed_text)
	for sentence in sentences:
		if get_word_count(sentence) <= 2:
			ignore_count = ignore_count + 1
	sentence_count = len(sentences) - ignore_count

	if sentence_count <= 0:
		sentence_count = 1

	average_sentence_length = round(float(word_count) / float(sentence_count), 1)

	# Get average syllables per word.
	syllable_count = 0
	for word in processed_text.split():
		syllable_count += _get_syllable_count(word)

	average_syllables_per_word = round(float(syllable_count) / float(word_count), 1)

	return round(206.835 - float(1.015 * average_sentence_length) - float(84.6 * average_syllables_per_word), 2)

def _get_syllable_count(word: str) -> int:
	"""
	Helper function to get the syllable count of a word.
	"""

	# See <http://eayd.in/?p=232>.
	exception_add = ["serious", "crucial"]
	exception_del = ["fortunately", "unfortunately"]

	co_one = ["cool", "coach", "coat", "coal", "count", "coin", "coarse", "coup", "coif", "cook", "coign", "coiffe", "coof", "court"]
	co_two = ["coapt", "coed", "coinci"]

	pre_one = ["preach"]

	syls = 0 # Added syllable number.
	disc = 0 # Discarded syllable number.

	# 1) if letters < 3: return `1`.
	if len(word) <= 3:
		syls = 1
		return syls

	# 2) if doesn't end with `ted` or `tes` or `ses` or `ied` or `ies`, discard `es` and `ed` at the end.
	# if it has only 1 vowel or 1 set of consecutive vowels, discard. (like `speed`, `fled` etc.)
	if word[-2:] == "es" or word[-2:] == "ed":
		double_and_triple_1 = len(regex.findall(r"[eaoui][eaoui]", word))
		if double_and_triple_1 > 1 or len(regex.findall(r"[eaoui][^eaoui]", word)) > 1:
			if word[-3:] == "ted" or word[-3:] == "tes" or word[-3:] == "ses" or word[-3:] == "ied" or word[-3:] == "ies":
				pass
			else:
				disc += 1

	# 3) discard trailing `e`, except where ending is `le`.
	le_except = ["whole", "mobile", "pole", "male", "female", "hale", "pale", "tale", "sale", "aisle", "whale", "while"]

	if word[-1:] == "e":
		if word[-2:] == "le" and word not in le_except:
			pass

		else:
			disc += 1

	# 4) check if consecutive vowels exists, triplets or pairs, count them as one.
	double_and_triple = len(regex.findall(r"[eaoui][eaoui]", word))
	tripple = len(regex.findall(r"[eaoui][eaoui][eaoui]", word))
	disc += double_and_triple + tripple

	# 5) count remaining vowels in word.
	num_vowels = len(regex.findall(r"[eaoui]", word))

	# 6) add one if starts with `mc`.
	if word[:2] == "mc":
		syls += 1

	# 7) add one if ends with `y` but is not surrouned by vowel.
	if word[-1:] == "y" and word[-2] not in "aeoui":
		syls += 1

	# 8) add one if `y` is surrounded by non-vowels and is not in the last word.
	for i, j in enumerate(word):
		if j == "y":
			if (i != 0) and (i != len(word) - 1): # pylint: disable=consider-using-in
				if word[i - 1] not in "aeoui" and word[i + 1] not in "aeoui":
					syls += 1

	# 9) if starts with `tri-` or `bi-` and is followed by a vowel, add one.
	if word[:3] == "tri" and word[3] in "aeoui":
		syls += 1

	if word[:2] == "bi" and word[2] in "aeoui":
		syls += 1

	# 10) if ends with `-ian`, should be counted as two syllables, except for `-tian` and `-cian`.
	if word[-3:] == "ian":
	# and (word[-4:] != "cian" or word[-4:] != "tian"):
		if word[-4:] == "cian" or word[-4:] == "tian":
			pass
		else:
			syls += 1

	# 11) if starts with `co-` and is followed by a vowel, check if exists in the double syllable dictionary, if not, check if in single dictionary and act accordingly.
	if word[:2] == "co" and word[2] in "eaoui":

		if word[:4] in co_two or word[:5] in co_two or word[:6] in co_two:
			syls += 1
		elif word[:4] in co_one or word[:5] in co_one or word[:6] in co_one:
			pass
		else:
			syls += 1

	# 12) if starts with `pre-` and is followed by a vowel, check if exists in the double syllable dictionary, if not, check if in single dictionary and act accordingly.
	if word[:3] == "pre" and word[3] in "eaoui":
		if word[:6] in pre_one:
			pass
		else:
			syls += 1

	# 13) check for `-n't` and cross match with dictionary to add syllable.
	negative = ["doesn't", "isn't", "shouldn't", "couldn't", "wouldn't", "doesn’t", "isn’t", "shouldn’t", "couldn’t", "wouldn’t"]

	if word[-3:] == "n't" or word[-3:] == "n’t":
		if word in negative:
			syls += 1
		else:
			pass

	# 14) Handling the exceptional words.
	if word in exception_del:
		disc += 1

	if word in exception_add:
		syls += 1

	# Calculate the output.
	return num_vowels - disc + syls

def get_word_count(xhtml: str) -> int:
	"""
	Get the word count from an XHTML string.

	INPUTS
	xhtml: A string of XHTML

	OUTPUTS
	The number of words in the XHTML string.
	"""

	# Remove MathML.
	xhtml = regex.sub(r"<(m:)?math.+?</(m:)?math>", " ", xhtml)

	# Remove HTML elements.
	xhtml = regex.sub(r"<title[^>]*?>.+?</title>", " ", xhtml)
	xhtml = regex.sub(r"<.+?>", " ", xhtml, flags=regex.DOTALL)

	# Remove word-connecting dashes, apostrophes, commas, and slashes (e.g. `and/or`). They count as a word boundry but they shouldn't.
	xhtml = regex.sub(fr"[\p{{Letter}}0-9][\-\'’‘\,\.\/{se.NO_BREAK_HYPHEN}{se.SHY_HYPHEN}][\p{{Letter}}0-9]", "x", xhtml)

	# Replace some formatting characters.
	xhtml = regex.sub(fr"[…–—―{se.NO_BREAK_SPACE}‘’“”\{{\}}\(\)]", " ", xhtml)

	# Get the word count.
	return len(regex.findall(r"\b\w+\b", xhtml))

def has_css_class(class_attribute: str, class_to_find: str) -> bool:
	"""
	Test if a `@class` attribute value contains a given class.
	"""

	return regex.search(rf'(?<!\S){regex.escape(class_to_find)}(?!\S)', class_attribute) is not None

def _replace_character_references(match_object: regex.Match[str]) -> str:
	"""
	Replace most XML character references with literal characters.

	This function excludes ", ', &, >, and < (&amp;, &lt;, and &gt;), since
	un-escaping them would create an invalid document.
	"""

	entity = match_object.group(0).lower()

	retval = entity

	# Explicitly whitelist the six (nine) essential character references.
	try:
		if entity in ["&gt;", "&lt;", "&amp;", "&quot;", "&apos;", "&#62;", "&#60;", "&#38;", "&#x3e;", "&#x3c;", "&#x26;"]:
			retval = entity
		# Convert base 16 references.
		elif entity.startswith("&#x"):
			retval = chr(int(entity[3:-1], 16))
		# Convert base 10 references.
		elif entity.startswith("&#"):
			retval = chr(int(entity[2:-1]))
		# Convert named references.
		else:
			retval = html.entities.html5[entity[1:]]
	except (ValueError, KeyError):
		pass

	return retval

def _indent(tree: etree.Element, space:str="\t"):
	"""
	Indent an lxml tree using the given space characters.
	"""

	if len(tree) > 0:
		level = 0
		indentation = "\n" + level * space
		_indent_children(tree, 1, space, [indentation, indentation + space])
	else:
		tree.text = "\n"

def _indent_children(elem: etree.Element, level: int, one_space: str, indentations: list[str], has_child_tails: bool=False):
	"""
	Recursive helper function implementing indent levels for lxml tree.
	"""

	# Reuse indentation strings for speed.
	if len(indentations) <= level:
		indentations.append(indentations[-1] + one_space)

	# Start a new indentation level for the first child.
	child_indentation = indentations[level]

	# Check if any children have tail content.
	if not has_child_tails:
		if len(elem) > 0 and elem.text and not regex.match(r"^[\n\t ]+$", elem.text):
			has_child_tails = True
		else:
			for child in elem:
				if (child.tail and not regex.match(r"^[\n\t ]+$", child.tail)):
					has_child_tails = True
					break

	# If the element text is empty, start a new indentation level.
	if not elem.text or regex.match(r"^[\n\t ]+$", elem.text):
		if has_child_tails:
			elem.text = ""
		else:
			elem.text = child_indentation
	else:
		_unwrap_text(elem, remove_trailing_space=False)

	# Recursively indent all children.
	for child in elem:
		# Pre elements preserve whitespace
		if child.tag == "{http://www.w3.org/1999/xhtml}pre":
			continue

		if len(child) > 0:
			if has_child_tails:
				next_level = level
			else:
				next_level = level + 1
			_indent_children(child, next_level, one_space, indentations, has_child_tails)

		next_child = child.getnext()

		# Remove line wraps and extra whitespace from child text, except in metadata elements containing escaped XHTML.
		if child.text and not regex.match(r"^[\n\t ]+$", child.text):
			if child.tag is etree.Comment:
				child.text = regex.sub(r" *\n[\n\t ]*", child_indentation, child.text)
			elif child.tag not in {"{http://purl.org/dc/elements/1.1/}description"}:
				_unwrap_text(child, remove_trailing_space=True)
				child.text = regex.sub(r"[\t ]+", " ", child.text)

		# Handle different cases for indentation in child tail content.
		if not child.tail or regex.match(r"^[\n\t ]+$", child.tail):
			if next_child is None:
				if has_child_tails:
					child.tail = ""
				else:
					child_indentation = indentations[level - 1]
					child.tail = child_indentation
			elif child.tag == "{http://www.w3.org/1999/xhtml}br":
				if has_child_tails:
					child_indentation = indentations[level - 1]
				child.tail = child_indentation
			elif not has_child_tails and next_child.tag == "{http://www.w3.org/1999/xhtml}br":
				child.tail = child_indentation
			elif not has_child_tails and not child.tail and next_child.tag in PHRASING_TAGS:
				child.tail = ""
			elif has_child_tails:
				if not child.tail or next_child.tag == "{http://www.w3.org/1999/xhtml}br":
					child.tail = ""
				else:
					child.tail = " "
			else:
				child.tail = child_indentation
		else:
			# Remove line wraps and extra whitespace in child tail.
			_unwrap_tail(child, remove_trailing_space=next_child is None)
			child.tail = regex.sub(r"[\t ]+", " ", child.tail)
			# Add special indentation for `<br>` element with non-empty tail.
			if child.tag == "{http://www.w3.org/1999/xhtml}br":
				child_indentation = indentations[level - 1]
				child.tail = child_indentation + (child.tail or "")

def _unwrap_text(elem: etree.Element, remove_trailing_space: bool):
	"""
	Remove line wraps from text content of element.
	"""
	elem.text = regex.sub(r"^\n[\n\t ]*", "", elem.text or "")
	if remove_trailing_space:
		elem.text = regex.sub(r"\n[\n\t ]*$", "", elem.text or "")
	elem.text = regex.sub(r" *\n[\n\t ]*", " ", elem.text or "")

def _unwrap_tail(elem: etree.Element, remove_trailing_space: bool):
	"""
	Remove line wraps from tail content of element.
	"""
	if elem.tag == "{http://www.w3.org/1999/xhtml}br":
		elem.tail = regex.sub(r"^\n[\n\t ]*", "", elem.tail or "")
	else:
		elem.tail = regex.sub(r"^\n[\n\t ]*", " ", elem.tail or "")
	if remove_trailing_space:
		elem.tail = regex.sub(r"\n[\n\t ]*$", "", elem.tail or "")
	elem.tail = regex.sub(r" *\n[\n\t ]*", " ", elem.tail or "")

def format_xml_file(filename: Path) -> None:
	"""
	Pretty-print well-formed XML and save to file.
	Detects if the filename is XHTML, SVG, OPF, or plain XML and adjusts formatting accordingly.

	INPUTS
	filename: A file containing well-formed XML

	OUTPUTS
	None.
	"""

	with open(filename, "r+", encoding="utf-8") as file:
		xml = se.read_utf8(file)

		if filename.suffix == ".xhtml":
			processed_xml = format_xhtml(xml)
		elif filename.suffix == ".svg":
			processed_xml = format_svg(xml)
		elif filename.suffix == ".opf":
			processed_xml = format_opf(xml)
		elif filename.name == "se-lint-ignore.xml":
			processed_xml = format_se_lint_ignore(xml)
		else:
			processed_xml = format_xml(xml)

		if processed_xml != xml:
			file.seek(0)
			file.write(processed_xml)
			file.truncate()

def _format_style_elements(tree: etree.Element):
	"""
	Find <style> elements in an XML etree, and pretty-print the CSS inside of them.
	The passed tree is modified in-place.

	INPUTS
	tree: An XML etree.

	OUTPUTS
	None.
	"""

	try:
		for node in tree.xpath("//svg:style", namespaces={"xhtml": "http://www.w3.org/1999/xhtml", "svg": "http://www.w3.org/2000/svg"}):
			css = format_css(node.text)

			# Get the `<style>` element's indentation.
			indent = node.xpath("./preceding-sibling::text()[1]")[0].replace("\n", "")

			# Indent the CSS one level deeper than the `<style>` element.
			css = "".join(indent + "\t" + line + "\n" for line in css.splitlines())
			css = css.strip("\n")
			css = regex.sub(r"^\s+$", "", css, flags=regex.MULTILINE) # Remove indents from lines that are just white space.

			node.text = "\n" + css + "\n" + indent
	except se.InvalidCssException as ex:
		raise ex
	except Exception as ex:
		raise se.InvalidCssException(f"Couldn’t parse CSS: {ex}")

def _format_xml_str(xml: str, canonicalize: bool=True) -> etree.Element:
	"""
	Given a string of well-formed XML, return a pretty-printed etree.

	INPUTS
	xml: A string of well-formed XML.
	canonicalize: Whether to canonicalize the XML before formatting.

	OUTPUTS
	An etree representing the pretty-printed XML.
	"""

	# `huge_tree` allows XML files of arbitrary size, like _The Personal Memoirs of Ulysses S. Grant_.
	custom_parser = etree.XMLParser(huge_tree=True)
	tree = etree.fromstring(str.encode(xml), parser=custom_parser)

	if canonicalize:
		canonical_bytes = etree.tostring(tree, method="c14n")
		tree = etree.fromstring(canonical_bytes, parser=custom_parser)
	else:
		_sort_xml_attributes(tree)

	_indent(tree, space="\t")

	# Remove white space around attribute values.
	for node in tree.xpath("//*[attribute::*[re:test(., '^\\s+') or re:test(., '\\s+$')]]", namespaces={"re": "http://exslt.org/regular-expressions"}):
		for attribute in node.keys():
			value = node.get(attribute)
			value = regex.sub(r"^\s+", "", value)
			value = regex.sub(r"\s+$", "", value)
			node.set(attribute, value)

	return tree

def _escape_href_attributes(tree: etree.Element) -> None:
	"""
	Percent-escape href attributes while preserving URI delimiters and existing escapes.
	"""

	for node in tree.xpath("//*[@href]"):
		node.set("href", quote(node.get("href"), safe=":/?#[]@!$&'()*+,;=%"))

def _sort_xml_attributes(tree: etree.Element) -> None:
	"""
	Sort attributes in-place using canonical XML attribute order.
	"""

	for node in tree.iter():
		if not isinstance(node.tag, str) or len(node.attrib) < 2:
			continue

		attributes = sorted(node.attrib.items(), key=lambda item: (etree.QName(item[0]).namespace or "", etree.QName(item[0]).localname))
		node.attrib.clear()

		for name, value in attributes:
			node.set(name, value)

def _xml_tree_to_string(tree: etree.Element, doctype: str | None = None) -> str:
	"""
	Given an XML etree, return a string representing the etree's XML.

	INPUTS
	tree: An XML etree.

	OUTPUTS
	A string representing the etree's XML.
	"""

	xml = """<?xml version="1.0" encoding="utf-8"?>\n""" + etree.tostring(tree, encoding="unicode", doctype=doctype) + "\n"

	# Normalize unicode characters.
	xml = unicodedata.normalize("NFC", xml)

	return xml

def format_xml(xml: str) -> str:
	"""
	Pretty-print well-formed XML.

	INPUTS
	xml: A string of well-formed XML.

	OUTPUTS
	A string of pretty-printed XML.
	"""

	try:
		tree = _format_xml_str(xml)
	except Exception as ex:
		raise se.InvalidXmlException(f"Couldn’t parse XML file: {ex}")

	# Pull out the `doctype` if there is one, as etree seems to eat it.
	doctypes = regex.search(r"<!doctype[^>]+?>", xml, flags=regex.IGNORECASE)

	return _xml_tree_to_string(tree, doctypes.group(0) if doctypes else None)

def format_se_lint_ignore(xml: str) -> str:
	"""
	Pretty-print well-formed XML of an S.E. lint ignore file, and order various elements.

	INPUTS
	xml: A string of well-formed XML representing an S.E. lint ignore file.

	OUTPUTS
	A string of pretty-printed XML.
	"""

	try:
		dom = se.easy_xml.EasyXmlTree(xml)

		root = dom.xpath("/se-lint-ignore")[0]

		# Sort `<line>` nodes first.
		for ignore_node in root.xpath("./file/ignore[./line]"):
			ordered_line_nodes = natsorted(ignore_node.xpath("./line"), key=lambda x: x.text)

			ignore_node.children = ordered_line_nodes + ignore_node.xpath("./reason")

		ordered_file_nodes = natsorted(root.xpath("./file[@path]"), key=lambda x: x.get_attr("path"))
		for file_node in ordered_file_nodes:
			# Sort nodes by code.
			ordered_ignore_nodes = natsorted(file_node.xpath("./ignore[@code]"), key=lambda x: x.get_attr("code"))

			file_node.children = ordered_ignore_nodes

		root.children = ordered_file_nodes

		tree = _format_xml_str(root.to_string())

	except Exception as ex:
		raise se.InvalidXmlException(f"Couldn’t parse XML file: {ex}")

	# Pull out the `doctype` if there is one, as etree seems to eat it.
	doctypes = regex.search(r"<!doctype[^>]+?>", xml, flags=regex.IGNORECASE)

	return _xml_tree_to_string(tree, doctypes.group(0) if doctypes else None)

def format_xhtml(xhtml: str) -> str:
	"""
	Pretty-print well-formed XHTML.

	INPUTS
	xhtml: A string of well-formed XHTML

	OUTPUTS
	A string of pretty-printed XHTML.
	"""

	# `re` enables regular expressions in xpath.
	namespaces = {"xhtml": "http://www.w3.org/1999/xhtml", "epub": "http://www.idpf.org/2007/ops", "re": "http://exslt.org/regular-expressions"}

	# Epub3 doesn't allow named entities, so convert them to their unicode equivalents.
	# But, don't unescape the metadata file `dc:description` accidentally.
	xhtml = regex.sub(r"&(?!(amp|lt|gt|quot|apos|#38|#60|#62|#x26|#x3c|#x3e);)#?\w+;", _replace_character_references, xhtml, flags=regex.IGNORECASE)

	# Remove unnecessary `doctype`s which can cause `xmllint` to hang.
	xhtml = regex.sub(r"<!DOCTYPE[^>]+?>", "", xhtml)

	# Remove white space between opening/closing tag and text nodes.
	# We do this first so that we can still format line breaks after `<br/>`.
	# Exclude comments.
	xhtml = regex.sub(r"(<(?:[^!/][^>]*?[^/]|[a-z])>)\s+([^\s<])", r"\1\2", xhtml, flags=regex.IGNORECASE)
	xhtml = regex.sub(r"([^\s>])\s+(</[^>]+?>)", r"\1\2", xhtml)

	try:
		tree = _format_xml_str(xhtml, canonicalize=False)
	except Exception as ex:
		raise se.InvalidXhtmlException(f"Couldn’t parse XHTML file: {ex}")

	xml_default_namespace = "http://www.w3.org/XML/1998/namespace"

	# Lowercase attribute names.
	for node in tree.xpath("//*[attribute::*[re:test(local-name(), '[A-Z]')]]", namespaces=namespaces):
		for key, value in node.items(): # Iterate over attributes.
			node.attrib.pop(key) # Remove the attribute.

			# Re-add the lowercased attribute, but if it's in the `xml:` namespace (like `xml:lang`), then we need a special case.
			if key.startswith(f"{{{xml_default_namespace}}}"):
				# We have to do this roundabout way for the default `xml:` namespace because lxml sucks.
				node.set(etree.QName(xml_default_namespace, key.replace(f"{{{xml_default_namespace}}}", "").lower()), value)
			else:
				node.set(key.lower(), value)

			print(_xml_tree_to_string(node))

	# Sort classes alphabetically, except the `eoc` class always comes last.
	for node in tree.xpath("//*[re:test(@class, '\\s')]", namespaces=namespaces):
		# Sort class elements.
		classes = regex.split(r"\s+", node.get("class"))
		classes = sorted(classes, key=str.lower)

		# Move `eoc` to the end, if it exists.
		if "eoc" in classes:
			classes += [classes.pop(classes.index("eoc"))]

		# Set the new class value.
		node.set("class", " ".join(classes))

	# Sort `epub:type` alphabetically, but put semantics that are part of the epub spec (i.e., without a namespace) first.
	for node in tree.xpath("//*[re:test(@epub:type, '\\s')]", namespaces=namespaces):
		items = regex.split(r"\s+", node.get("{http://www.idpf.org/2007/ops}type"))

		epub_items: list[str] = []
		namespaced_items: list[str] = []

		for item in items:
			if ":" in item:
				namespaced_items.append(item)
			else:
				epub_items.append(item)

		epub_items = sorted(epub_items, key=str.lower)
		namespaced_items = sorted(namespaced_items, key=str.lower)

		value = " ".join(epub_items) + " " + " ".join(namespaced_items)
		value = value.strip()

		node.set("{http://www.idpf.org/2007/ops}type", value)

	# Lowercase element names.
	for node in tree.xpath("//*[re:test(local-name(), '[A-Z]')]", namespaces=namespaces):
		node.tag = node.tag.lower()

	# Format `<style>` elements.
	_format_style_elements(tree)

	_escape_href_attributes(tree)

	# Remove white space between non-tags and `<br/>`.
	xhtml = regex.sub(r"([^>\s])\s+<br/>", r"\1<br/>", _xml_tree_to_string(tree))

	return xhtml

def format_opf(xml: str) -> str:
	"""
	Pretty-print well-formed OPF XML.

	INPUTS
	xml: A string of well-formed OPF XML

	OUTPUTS
	A string of pretty-printed XML.
	"""

	# Replace HTML entities in `<dc:description>` so we can clean it too.
	# We re-establish them later. Don't use `html.unescape()` because that will unescape things like `&amp;` which would make an invalid XML document. (`&amp;` may appear in translator info, or other parts of the metadata that are not `<dc:description>`.
	xml = xml.replace("&lt;", "<")
	xml = xml.replace("&gt;", ">")
	xml = xml.replace("&amp;amp;", "&amp;") # Unescape escaped ampersands, which appear in `<dc:description>` only.

	# Canonicalize and format XML.
	try:
		tree = _format_xml_str(xml)
	except Exception as ex:
		raise se.InvalidXmlException(f"Couldn’t parse OPF file: {ex}")

	_escape_href_attributes(tree)

	# Format the description, then escape it.
	for node in tree.xpath("/opf:package/opf:metadata/dc:description", namespaces={"dc": "http://purl.org/dc/elements/1.1/", "opf": "http://www.idpf.org/2007/opf"}):
		# Convert the node contents to escaped text.
		xhtml = node.text # This preserves the initial newline and indentation.

		if xhtml is None:
			xhtml = ""

		for child in node:
			xhtml += etree.tostring(child, encoding="unicode")

		# After composing the string, lxml adds namespaces to every element. The only way to remove them is with regex.
		xhtml = regex.sub(r"\sxmlns(:.+?)?=\"[^\"]+?\"", "", xhtml)

		# Make some easy fixes.
		xhtml = regex.sub(r"<p>\s+", "<p>", xhtml)
		xhtml = regex.sub(r"\s+</p>", "</p>", xhtml)

		# Remove the children so that we can replace them with the escaped XHTML.
		for child in node:
			node.remove(child)

		node.text = xhtml

	return _xml_tree_to_string(tree)

def format_svg(svg: str) -> str:
	"""
	Pretty-print well-formed SVG XML.

	INPUTS
	svg: A string of well-formed SVG XML.

	OUTPUTS
	A string of pretty-printed SVG XML.
	"""

	try:
		tree = _format_xml_str(svg)
	except Exception as ex:
		raise se.InvalidXmlException(f"Couldn’t parse SVG file: {ex}")

	# Make sure `@viewBox` is correctly-cased.
	for node in tree.xpath("/svg:svg", namespaces={"svg": "http://www.w3.org/2000/svg"}):
		for key, value in node.items(): # Iterate over attributes.
			if key.lower() == "viewbox":
				node.attrib.pop(key) # Remove the attribute.
				node.attrib["viewBox"] = value # Re-add the attribute, correctly-cased.
				break

	# Make sure `<title>` is the first child.
	for node in tree.xpath("/svg:svg/svg:title[preceding-sibling::*]", namespaces={"svg": "http://www.w3.org/2000/svg"}):
		node.getparent().insert(0, node)
		_indent(tree, space="\t")

	# Format `<style>` elements.
	_format_style_elements(tree)

	return _xml_tree_to_string(tree)

def _format_css_component_list(content: list[Node], in_selector:bool=False, in_paren_block:bool=False) -> str:
	"""
	Helper function for CSS formatting that formats a series of CSS components, like the individual parts of a selector.

	INPUTS
	content: A list of component values generated by the tinycss2 library

	OUTPUTS
	A string of formatted CSS
	"""

	output = ""

	for token in content:
		if isinstance(token, IdentToken):
			if output.endswith("| ") or output.endswith("|= ") or output.endswith("^= ") or output.endswith("~= ") or output.endswith("*= ") or output.endswith("|| "):
				output = output.rstrip()

			if token.lower_value == "currentcolor": # Special case.
				output += "currentColor"
			else:
				output += token.lower_value

		elif isinstance(token, LiteralToken):
			if token.value == ":" and in_paren_block:
				output += token.value + " "
			elif token.value == ";":
				output = output.rstrip() + token.value + (" " if in_paren_block else "\n")
			elif token.value == ",":
				output = output.rstrip() + token.value + (" " if in_paren_block or not in_selector else "\n")
			elif token.value == "=":
				# `>=` and `<=` should be surrounded by spaces, but they aren't recognized as separate tokens in tinycss2 yet. These are typically used in media queries.
				if output.endswith("< ") or output.endswith("> "):
					output = output.rstrip() + token.value + " "
				elif not in_paren_block:
					output += " " + token.value + " "
				else:
					output += token.value
			elif token.value == "*":
				if in_paren_block:
					output += " " + token.value + " "
				else:
					output += token.value
			elif token.value in ("<", ">", "+", "-", "/"):
				output += " " + token.value + " "
			elif token.value in ("|", "|=", "^=", "~=", "*=", "||"):
				output = output.rstrip() + token.value
			else:
				output += token.value

		elif isinstance(token, DimensionToken):
			if token.representation == "0":
				output += "0"
			else:
				# Remove leading `0` from dimensions.
				output += token.representation.lstrip("0") + token.lower_unit

		elif isinstance(token, NumberToken):
			output += token.representation

		elif isinstance(token, FunctionBlock):
			output += token.name + "(" + _format_css_component_list(token.arguments, in_selector, True) + ")"

		elif isinstance(token, URLToken):
			output += f"url(\"{token.value}\")"

		elif isinstance(token, PercentageToken):
			if token.representation == "0":
				output += "0"
			else:
				output += token.representation + "%"

		elif isinstance(token, WhitespaceToken):
			output += " "

		elif isinstance(token, HashToken):
			output += f"#{token.value}"

		elif isinstance(token, StringToken):
			output += token.representation

		elif isinstance(token, ParenthesesBlock):
			output += f"({_format_css_component_list(token.content, in_selector, True)})"

		elif isinstance(token, SquareBracketsBlock):
			output += f"[{_format_css_component_list(token.content, in_selector, True)}]"

	# Collapse multiple spaces, and spaces at the start of lines.
	output = regex.sub(r" +", " ", output)
	output = regex.sub(r"^ ", "", output, flags=regex.MULTILINE)

	# `:` can be valid as a naked pseudo-class (e.g. `x y :first-child`), or as a connected pseudo-class (e.g. `x y:first-child`) but not like `x y: first-child`.
	if not in_paren_block:
		output = output.replace(": ", ":")

	# Replace naked `:pseudo-class` selectors with `*`.
	output = output.replace(" :", " *:")

	# Removing spaces after `:` may mess up media queries like `@media all and (prefers-color-scheme: dark)` -> `@media all and (prefers-color-scheme:dark)`.
	# Here we try to re-add spaces after a `:` if it's within a paren block.
	# We could do this during parsing but we would need to peek ahead to the next item in the loop which is too much trouble right now.
	output = regex.sub(r"\(([^\"\s)]+?):([^\"\s]+?)", r"(\1: \2", output)

	return output.strip()

def _format_css_supports_condition(content: list[Node]) -> str:
	"""
	Format an @supports condition while preserving the syntax of selector tests.
	"""

	output = ""

	for token in content:
		if isinstance(token, ParenthesesBlock):
			# Parentheses can enclose either a declaration or another condition.
			if isinstance(tinycss2.parser.parse_one_declaration(token.content), Declaration):
				output += f"({_format_css_component_list(token.content, in_paren_block=True)})"
			else:
				output += f"({_format_css_supports_condition(token.content)})"
		elif isinstance(token, WhitespaceToken):
			output += " "
		elif isinstance(token, IdentToken):
			output += token.lower_value
		elif isinstance(token, FunctionBlock) and token.name.lower() == "selector":
			# Trim whitespace tokens at the edges so escaped spaces and selector syntax are preserved.
			start = 0
			end = len(token.arguments)
			while start < end and isinstance(token.arguments[start], WhitespaceToken):
				start += 1
			while end > start and isinstance(token.arguments[end - 1], WhitespaceToken):
				end -= 1

			output += f"{token.name}({tinycss2.serializer.serialize(token.arguments[start:end])})"
		else:
			output += tinycss2.serializer.serialize([token])

	return output.strip()

def _format_css_rules(content: list[Node], indent_level: int) -> str:
	"""
	Helper function for CSS formatting that formats a list of CSS selectors.

	INPUTS
	content: A list of component values generated by the tinycss2 library

	OUTPUTS
	A string of formatted CSS
	"""

	output = ""

	for token in tinycss2.parser.parse_rule_list(content):
		if isinstance(token, ParseError):
			raise se.InvalidCssException(f"Couldn’t parse CSS: {token.message}")

		if isinstance(token, QualifiedRule):
			output += ("\t" * indent_level) + _format_css_component_list(token.prelude, True).replace("\n", "\n" + ("\t" * indent_level)) + "{\n" + _format_css_declarations(token.content, indent_level + 1) + "\n" + ("\t" * indent_level) + "}\n\n"

		elif isinstance(token, AtRule):
			if token.lower_at_keyword == "supports":
				prelude = _format_css_supports_condition(token.prelude)
			else:
				prelude = _format_css_component_list(token.prelude, True).replace("\n", " ")

			output += ("\t" * indent_level) + "@" + token.lower_at_keyword + " " + prelude + "{\n" + _format_css_rules(token.content or [], indent_level + 1) + "\n" + ("\t" * indent_level) + "}\n\n"

		elif isinstance(token, Comment):
			# House style: If the comment starts with `/* End`, then attach it to the previous block.
			if token.value.strip().lower().startswith("end"):
				output = output.rstrip() + "\n"

			output += ("\t" * indent_level) + "/* " + token.value.strip() + " */\n"

			if token.value.strip().lower().startswith("end"):
				output += "\n"

	return output.rstrip()

def _format_css_declarations(content: list[Node], indent_level: int) -> str:
	"""
	Helper function for CSS formatting that formats a list of CSS properties, like `margin: 1em;`.

	INPUTS
	content: A list of component values generated by the `tinycss2` library.

	OUTPUTS
	A string of formatted CSS
	"""

	output = ""

	tokens = tinycss2.parser.parse_declaration_list(content)

	# Hold on to your butts...
	# When we alpha-sort declarations, we want to keep comments that are on the same line attached to that declaration after it's reordered.
	# To do this, first create a list of sorted_declarations that is list of tuples.
	# The first tuple value is the declaration itself, and the second is a comment on the same line, if it exists.
	# While we do this, remove those same-line comments from our master list of tokens, so that we don't process them twice later when we iterate over the master list again.
	sorted_declarations: list[tuple[Declaration, Comment|None]] = []
	i = 0
	while i < len(tokens):
		token = tokens[i]
		if isinstance(token, Declaration):
			next_token = tokens[i + 1] if i + 1 < len(tokens) else None
			next_next_token = tokens[i + 2] if i + 2 < len(tokens) else None

			if i + 1 < len(tokens) and isinstance(next_token, Comment):
				sorted_declarations.append((token, next_token))
				tokens.pop(i + 1) # Remove from the master list.

			# Use regex to test if the token is on the same line, i.e. if the intervening white space doesn't include a newline.
			elif i + 2 < len(tokens) and isinstance(next_token, WhitespaceToken) and regex.match(r"[^\n]+", next_token.value) and isinstance(next_next_token, Comment):
				sorted_declarations.append((token, next_next_token))
				tokens.pop(i + 1) # Remove from the master list
				tokens.pop(i + 1)

			else:
				# Special case in alpha-sorting: Sort `-epub-*` properties as if `-epub-` didn't exist.
				# Note that we modify `token.name`, which *doesn't* change `token.lower_name`; and we use `token.name` for sorting, but `token.lower_name` for output, so we don't have to undo this before outputting.
				token.name = regex.sub(r"^-([a-z]+?)-(.+)", r"\2-\1-\2", token.name)
				sorted_declarations.append((token, None))

		i = i + 1

	# Actually sort declaration tokens and their associated comments, if any.
	sorted_declarations.sort(key = lambda x : x[0].name)

	# Now, sort the master token list using an intermediary list, `output_tokens`.
	# This will iterate over all tokens, including non-declaration tokens. If we encounter a declaration, pull the nth declaration out of our sorted list instead.

	output_tokens: list[tuple[Node, Comment|None]] = []
	current_declaration_number = 0
	for token in tokens:
		if isinstance(token, ParseError):
			raise se.InvalidCssException(f"Couldn’t parse CSS: {token.message}")

		# Append the declaration to the output based on its sorted index.
		# This will sort declarations but keep things like comments before and after declarations in the expected order.
		if isinstance(token, Declaration):
			output_tokens.append(sorted_declarations[current_declaration_number])
			current_declaration_number = current_declaration_number + 1
		else:
			output_tokens.append((token, None))

	# `tokens` is now a alpha-sorted list of tuples of (token, comment).
	tokens = output_tokens

	for token in tokens:
		comment = token[1]
		token = token[0]

		if isinstance(token, ParseError):
			raise se.InvalidCssException(f"Couldn’t parse CSS: {token.message}")

		if isinstance(token, Declaration):
			output += ("\t" * indent_level) + token.lower_name + ": "

			output += _format_css_component_list(token.value)

			if token.important:
				output += " !important"

			output += ";"

			if comment:
				output += " /* " + comment.value.strip() + " */"

			output += "\n"

		if isinstance(token, Comment):
			output = output.rstrip()
			if output == "":
				output += ("\t" * indent_level) + "/* " + token.value.strip() + " */\n"
			else:
				output += " /* " + token.value.strip() + " */\n"

	return output.rstrip()

def format_css(css: str) -> str:
	"""
	Format a string of CSS to house style.

	INPUTS
	css: A string of well-formed CSS

	OUTPUTS
	A string of formatted CSS
	"""

	css_header = ""
	css_body = ""

	for token in tinycss2.parser.parse_stylesheet(css, skip_comments=False):
		if isinstance(token, ParseError):
			raise se.InvalidCssException(token.message)

		if isinstance(token, AtRule):
			# These three (should) occur at the head of the CSS.
			if token.lower_at_keyword == "charset":
				css_header += "@" + token.lower_at_keyword + " \"" + cast(StringToken, token.prelude[1]).value.lower() + "\";\n"

			if token.lower_at_keyword == "namespace":
				css_header += "@" + token.lower_at_keyword + " " + cast(IdentToken, token.prelude[1]).value + " \"" + cast(StringToken, token.prelude[3]).value + "\";\n"

			if token.lower_at_keyword == "font-face":
				css_header += "\n@" + token.lower_at_keyword + "{\n" + _format_css_declarations(token.content or [], 1) + "\n}\n"

			# Unlike the previous items, these occur in the CSS body.
			if token.lower_at_keyword == "supports":
				css_body += "@supports " + _format_css_supports_condition(token.prelude) + "{\n" + _format_css_rules(token.content or [], 1) + "\n}\n\n"

			if token.lower_at_keyword == "media":
				css_body += "@" + token.lower_at_keyword + " " + _format_css_component_list(token.prelude).replace("\n", " ", True) + "{\n" + _format_css_rules(token.content or [], 1) + "\n}\n\n"

		# Selectors, including their rules.
		# tinycss2 differentiates between selectors and their rules that are at the top level, and selectors and rules in nested blocks (like `@supports`).
		elif isinstance(token, QualifiedRule):
			css_body += _format_css_component_list(token.prelude, True) + "{\n" + _format_css_declarations(token.content, 1) + "\n}\n\n"

		elif isinstance(token, Comment):
			# House style: If the comment starts with `/* End`, then attach it to the previous block.
			if token.value.strip().lower().startswith("end"):
				css_body = css_body.rstrip() + "\n"

			css_body += "/* " + token.value.strip() + " */\n"

			if token.value.strip().lower().startswith("end"):
				css_body += "\n"

	output = (css_header + "\n" + css_body).strip() + "\n"

	# Move opening parentheses next to at-rule names.
	output = regex.sub(r"^(\t*@[\p{Letter}]+) \(", r"\1(", output, flags=regex.MULTILINE)

	# Remove empty rules.
	output = regex.sub(r"^\t*[^\{\}]+?\{\s*\}\n", "", output, flags=regex.MULTILINE)

	return output

def remove_tags(text: str) -> str:
	"""
	Remove all HTML tags from a string.

	INPUTS
	text: Text that may have HTML tags

	OUTPUTS
	A string with all HTML tags removed
	"""

	return regex.sub(r"</?[\p{Letter}]+[^>]*?>", "", text)

def get_ordinal(number: str) -> str:
	"""
	Given an string representing an integer, return a string of the integer followed by its ordinal, like "nd" or "rd".

	INPUTS
	number: A string representing an integer like "1" or "2"

	OUTPUTS
	A string of the integer followed by its ordinal, like "1st" or "2nd"
	"""

	value = int(number)
	return "%d%s" % (value, "tsnrhtdd"[(math.floor(value / 10) % 10 != 1) * (value % 10 < 4) * value % 10::4]) # pylint: disable=consider-using-f-string

def titlecase(text: str) -> str:
	"""
	Titlecase a string according to SE house style.

	INPUTS
	text: The string to titlecase

	OUTPUTS
	A titlecased version of the input string
	"""

	# For some reason, `pip_titlecase()` doesn't do anything if the string is mostly (but not all) uppercase.
	# For example `STOPPING BY WOODS ON a SNOWY EVENING` would not be changed by `pip_titlecase()`.
	# So, convert to all lowercase first.
	text = text.lower()

	# Replace all white space except hair spaces and non-breaking spaces with a space character.
	text = regex.sub(fr"[^\S{se.HAIR_SPACE}{se.NO_BREAK_SPACE}]+", " ", text)

	text = pip_titlecase(text)

	# We make some additional adjustments here.

	# Lowercase HTML tags that titlecase might have screwed up. We just lowercase the entire contents of the tag, including attributes, since they're typically lowercased anyway. (Except for things like `alt`, but we won't be titlecasing images!)
	text = regex.sub(r"<(/?)([^>]+?)>", lambda result: "<" + result.group(1) + result.group(2).lower() + ">", text)

	# Uppercase roman numerals, but only if they are valid roman numerals and they are not `MIX` (which is much more likely to be an English word than a Roman numeral) or `DI` which may be an Italian word. May be preceded by a space or parenthesis.
	try:
		text = regex.sub(r"([\s\(])([ivxlcdm]+)(\b)", lambda result: result.group(1) + result.group(2).upper() + result.group(3) if result.group(2).upper() not in ("MIX", "DI") and roman.fromRoman(result.group(2).upper()) else result.group(1) + result.group(2), text, flags=regex.IGNORECASE)
	except roman.InvalidRomanNumeralError:
		pass

	# Lowercase `and`, `or`, and `of`, even if preceded by punctuation.
	text = regex.sub(r"([^\p{Letter}]) (And|Or)\b", lambda result: result.group(1) + " " + result.group(2).lower(), text)

	# `pip_titlecase()` capitalizes *all* prepositions preceded by parenthesis; we only want to capitalize ones that *aren't the first word of a subtitle*.
	# OK: `From Sergeant Bulmer (of the Detective Police) to Mr. Pendril`
	# OK: `Three Men in a Boat (To Say Nothing of the Dog)`
	text = regex.sub(r"\((For|Of|To)(.*?)\)(.+?)", lambda result: "(" + result.group(1).lower() + result.group(2) + ")" + result.group(3), text)

	# Uppercase words preceded by en or em dash.
	text = regex.sub(fr"([—–]{se.WORD_JOINER}?)([\p{{Lowercase_Letter}}])", lambda result: result.group(1) + result.group(2).upper(), text)

	# Lowercase `and`, if it's not the very first word, and not preceded by an em dash.
	text = regex.sub(r"(?<!^)\b(And|Nor)\b", lambda result: result.group(1).lower(), text)

	# Lowercase `the`, if preceded by a dash (like `Puss-in-Boots` or `Jack-in-the-Box`).
	text = regex.sub(r"\b(-)(In|The|Sur|Of|Au)\b", lambda result: result.group(1) + result.group(2).lower(), text)

	# Lowercase "in", if followed by a semicolon (but not words like `inheritance`).
	text = regex.sub(r"\b; In\b", "; in", text)

	# Lowercase `th’`, sometimes used poetically.
	text = regex.sub(r"\b Th’ \b", " th’ ", text)

	# Lowercase `o’`.
	text = regex.sub(r" O’ ", " o’ ", text)

	# Uppercase words that begin compound words, like `to-night` (which might appear in poetry).
	text = regex.sub(r" ([\p{Lowercase_Letter}])([\p{Lowercase_Letter}]+\-)", lambda result: " " + result.group(1).upper() + result.group(2), text)

	# Lowercase `from`, `with`, as long as they're not the first word and not preceded by a parenthesis.
	text = regex.sub(r"(?<!^)(?<!\()\b(From|With)\b", lambda result: result.group(1).lower(), text)

	# Capitalise the first word after an opening quote or italicisation that signifies a work.
	text = regex.sub(r"(‘|“|<i.*?epub:type=\".*?se:.*?\".*?>)([\p{Lowercase_Letter}])", lambda result: result.group(1) + result.group(2).upper(), text)

	# Lowercase `the` if preceded by `vs.`.
	text = regex.sub(r"(?:vs\.) The\b", "vs. the", text)

	# Lowercase `de`, `von`, `van`, `le`, `du` as in `Charles de Gaulle`, `Werner von Braun`, etc., and if not the first word and not preceded by an `&ldquo;`.
	text = regex.sub(r"(?<!^|“)\b(Von|Van Der|Van|Le|\b[aA] La|\b[àÀ] La|Des|De La|De|Du|Di|Del)\b", lambda result: result.group(1).lower(), text)

	# Uppercase word following `Or,`, since it is probably a subtitle.
	text = regex.sub(r"\bOr, ([\p{Lowercase_Letter}])", lambda result: "Or, " + result.group(1).upper(), text)

	# Uppercase word following `:`, except `or, `, which indicates a kind of subtitle.
	text = regex.sub(r": ([\p{Lowercase_Letter}])(?!r, )", lambda result: ": " + result.group(1).upper(), text)

	# Uppercase words after an initial contraction, like `O'Keefe` or `L'Affaire`, but only if there's at least 3 letters.
	# after, to prevent catching things like `I'm` or `E're`.
	text = regex.sub(r"\b([\p{Uppercase_Letter}]’)([\p{Lowercase_Letter}])([\p{Letter}]{2,})", lambda result: result.group(1) + result.group(2).upper() + result.group(3), text)

	# Uppercase letter after `Mc`.
	text = regex.sub(r"\bMc([\p{Lowercase_Letter}])", lambda result: "Mc" + result.group(1).upper(), text)

	# Uppercase first letter after beginning contraction.
	text = regex.sub(r"(\s|^)(’[\p{Lowercase_Letter}])", lambda result: result.group(1) + result.group(2).upper(), text)

	# Uppercase first letter.
	text = regex.sub(r"^(\p{Lowercase_Letter}])", lambda result: result.group(1).upper(), text)

	# Lowercase `by`.
	text = regex.sub(r"(\s)By(\s|%)", lambda result: result.group(1) + "by" + result.group(2), text)

	# Lowercase leading `d’`, as in `Marie d’Elle`.
	text = regex.sub(r"(?:\b|^)D’([\p{Letter}])", lambda result: "d’" + result.group(1).upper(), text)

	# # Uppercase letter after leading `L'`, as in `L'Affaire`.
	# text = regex.sub(r"(?:\b|^)L’([\p{Letter}])", lambda result: "L’" + result.group(1).upper(), text)

	# Uppercase `l’` as in `l’Affaire`, but not if it's a the first letter.
	text = regex.sub(r"(?<!^)L’([\p{Letter}])", lambda result: "l’" + result.group(1), text)

	# Uppercase leading `A-` as in `A-Breaking`.
	text = regex.sub(r"(\s)a\-([\p{Uppercase_Letter}])", lambda result: result.group(1) + "A-" + result.group(2), text)

	# Uppercase some known initialisms.
	text = regex.sub(r"(\s|^)(sos|md)(?:\b|$)", lambda result: result.group(1) + result.group(2).upper(), text, flags=regex.IGNORECASE)
	text = regex.sub(r"(\s)(bc|ad)(?:\b|$)", lambda result: result.group(1) + result.group(2).upper(), text, flags=regex.IGNORECASE)
	text = regex.sub(r"^(bc\s|ad\s[0-9]+)", lambda result: result.group(1).upper(), text, flags=regex.IGNORECASE)

	# Lowercase `À` (as in `À La Carte`) unless it's the first word.
	text = regex.sub(r"(?<!^)\bÀ\b", "à", text)

	# Uppercase initialisms.
	text = regex.sub(r"\b(([\p{Letter}]\.)+)", lambda result: result.group(1).upper(), text)

	# Uppercase No. as in Number.
	text = regex.sub(r"\b(no\.\s+)", lambda result: result.group(1).upper(), text)

	# Lowercase V. as in versus in a legal case.
	text = regex.sub(r"\b(V\.\s+)", lambda result: result.group(1).lower(), text)

	# Lowercase `mm` (millimeters, as in `50 mm gun`) unless it's followed by a period in which case it's likely `Mm.` (Monsieurs).
	text = regex.sub(r"(\s)MM(\s|$)", r"\1mm\2", text)

	# Lowercase `al-` (as in the Arabic definite article) unless it’s the first word.
	text = regex.sub(r"(?<!^)\bAl-", "al-", text)

	# Fix HTML entities.
	text = text.replace("&Amp;", "&amp;")

	# Lowercase `etc.`.
	text = text.replace("Etc.", "etc.")

	# `a.m.` and `p.m.` are always lowercased.
	text = regex.sub(r"(?<![a-z])([AP]\.M\.)(?![a-z])", lambda result: result.group(1).lower(), text, flags=regex.IGNORECASE)

	# Initialisms followed by `of` should have `of` lowercased.
	text = regex.sub(r"\b(([A-Z]\.)+) Of", r"\1 of", text)
	# Lowercase some special cases.
	text = regex.sub(r"([ap]\.m\.) To", r"\1 to", text)

	# Like `Will-o’-the-Wisp`.
	text = regex.sub(r"(?<=-)(O’|The)-", lambda result: result.group(1).lower() + "-", text)

	# Finally, some special exceptions.
	text = regex.sub(r"des Moines", "Des Moines", text)

	return text

def make_url_safe(text: str) -> str:
	"""
	Return a URL-safe version of the input. For example, the string "Mother's Day" becomes "mothers-day".

	INPUTS
	text: A string to make URL-safe

	OUTPUTS
	A URL-safe version of the input string
	"""

	# 1. Convert accented characters to unaccented characters.
	text = unidecode(text)

	# 2. Trim.
	text = text.strip()

	# 3. Convert title to lowercase.
	text = text.lower()

	# 4. Remove apostrophes.
	text = regex.sub(r"['‘’`]", "", text)

	# 5. Convert any non-digit, non-letter character to a space.
	text = regex.sub(r"[^0-9\p{Letter}]", " ", text)

	# 6. Convert any instance of one or more space to a dash.
	text = regex.sub(r"\s+", "-", text)

	# 7. Remove leading and trailing dashes.
	text = regex.sub(r"^\-+|\-+$", "", text)

	return text

def css_selector_to_class(selector: str) -> str:
	"""
	Convert a CSS selector to an equivalent class name, for example, `[epub|type~="z3998:verse"]` -> `epub-type-contains-word-z3998-verse`.

	INPUTS
	selector: A single CSS selector

	OUTPUTS
	A CSS class representing the selector
	"""

	# First, remove periods from string literals in the selector, like SE semantic inflection in `epub:type`. We can't remove periods in the entire selector because there might be class selectors involved.
	epub_type = regex.search(r"\"[^\"]+?\"", selector)
	if epub_type:
		selector = selector.replace(epub_type.group(), epub_type.group().replace(".", "-"))

	# Continue converting the selector to a CSS class.
	replacement_class = selector

	for match, replacement in SELECTOR_REPLACEMENTS.items():
		replacement_class = replacement_class.replace(match, replacement)

	replacement_class = regex.sub(r"\s+", "", replacement_class)
	replacement_class = regex.sub(r"-{2,}", "-", replacement_class).strip("-")

	return replacement_class

def simplify_css(css: str) -> str:
	"""
	Helper function to simplify a block of CSS for improved cross-ereader compatibility.

	INPUTS
	css: A string containing any number of CSS selectors and rules

	OUTPUTS
	A string representing the simplified CSS
	"""

	# First we replace some more "complex" selectors (like `:first-child`) with an equivalent class (like `.first-child`), since ADE doesn't handle them.
	# Currently this replacement isn't perfect, because occasionally lxml generates an xpath expression from the CSS selector that lxml itself can't evaluate, even though the `xpath` binary can!
	lines = css.splitlines()
	simplified_lines: list[str] = []
	for line in lines:
		simplified_line = line
		for pseudo_class_to_simplify in se.PSEUDO_CLASSES_TO_SIMPLIFY:
			while pseudo_class_to_simplify in simplified_line:
				split_selector = regex.split(fr"({pseudo_class_to_simplify}(\(.*?\))?)", simplified_line, 1)
				replacement_class = css_selector_to_class(split_selector[1])
				simplified_line = simplified_line.replace(split_selector[1], "." + replacement_class)

		if simplified_line != line:
			line = simplified_line

		simplified_lines.append(line)

	css = "\n".join(simplified_lines)

	css = css.replace("{,", ",")
	css = css.replace(",,", ",")

	# Replace shorthand CSS with longhand properties, another ADE screwup.
	css = regex.sub(r"margin:\s*([0-9]+[^\s]*|auto)(\s!important)?\s*;", "margin-top: \\1\\2;\n\tmargin-right: \\1\\2;\n\tmargin-bottom: \\1\\2;\n\tmargin-left: \\1\\2;", css)
	css = regex.sub(r"margin:\s*([0-9]+[^\s]*|auto)\s+([0-9]+[^\s]*|auto)(\s!important)?\s*;", "margin-top: \\1\\3;\n\tmargin-right: \\2\\3;\n\tmargin-bottom: \\1\\3;\n\tmargin-left: \\2\\3;", css)
	css = regex.sub(r"margin:\s*([0-9]+[^\s]*|auto)\s+([0-9]+[^\s]*|auto)\s+([0-9]+[^\s]*|auto)(\s!important)?\s*;", "margin-top: \\1\\4;\n\tmargin-right: \\2\\4;\n\tmargin-bottom: \\3\\4;\n\tmargin-left: \\2\\4;", css)
	css = regex.sub(r"margin:\s*([0-9]+[^\s]*|auto)\s+([0-9]+[^\s]*|auto)\s+([0-9]+[^\s]*|auto)\s+([0-9]+[^\s]*|auto)(\s!important)?\s*;", "margin-top: \\1\\5;\n\tmargin-right: \\2\\5;\n\tmargin-bottom: \\3\\5;\n\tmargin-left: \\4\\5;", css)

	# Replace some more poorly-supported CSS attributes.
	css = css.replace("all-small-caps;", "small-caps;\n\ttext-transform: lowercase;")
	css = regex.sub(r"text-align:\s*initial\s*;", "text-align: left;", css)

	# Include `all and` in `@media` queries, otherwise RMSDK will dump the entire stylesheet.
	css = regex.sub(r"@media\s*\(", "@media all and (", css)

	# Replace CSS namespace selectors with classes.
	# For example, `p[epub|type~="z3998:salutation"]` becomes `p.epub-type-z3998-salutation`.
	for line in regex.findall(r"\[[a-z]+\|[a-z]+(?:[\~\|\^\$\*]?\=\"[^\"]*?\")?\]", css):
		fixed_line = css_selector_to_class(line)
		css = css.replace(line, "." + fixed_line)

	return css

def generate_title(xhtml: str | EasyXmlTree) -> str:
	"""
	Generate the value for the <title> tag of a string of XHTML, based on the rules in the SE manual.

	INPUTS
	xhtml: A string of XHTML

	OUTPUTS
	A string representing the title for the document
	"""

	try:
		if isinstance(xhtml, str):
			dom = EasyXmlTree(xhtml)
		else:
			dom = deepcopy(xhtml)
	except Exception as ex:
		raise se.InvalidXhtmlException(f"Couldn’t parse XHTML file: {ex}")

	# Titlepages are the exception.
	if dom.xpath("/html/body//section[re:test(@epub:type, '\\btitlepage\\b')]"):
		return "Titlepage"

	title = ""

	# Do we have an hgroup element in the first `<section>` or `<article>` to process?
	# Only match `<hgroup>`s that do not have a ancestor containing an `<h#>` or `<header>` (which presumably contains an `<h#>` element). Note how we exclude `<header>`s that contain an `<hgroup>`, otherwise we would match ourselves!
	hgroup_elements = dom.xpath("/html/body/*[re:test(name(), '(article|section|nav)')][1]//hgroup[not(ancestor::*[./*[re:test(name(), '^h[1-6]$') or (name() = 'header' and not(./hgroup))]])]")
	if hgroup_elements:
		hgroup_element = hgroup_elements[0]

		# Strip any endnote references first.
		for node in hgroup_element.xpath("//*[contains(@epub:type, 'noteref')]"):
			node.remove()

		closest_parent_sections = hgroup_element.xpath("./ancestor::*[name() = 'section' or name() = 'article'][1]")

		if closest_parent_sections:
			closest_parent_section = closest_parent_sections[0]
		else:
			raise se.InvalidSeEbookException("No [xhtml]<section>[/] or [xhtml]<article>[/] element for [xhtml]<hgroup>[/].")

		# If the closest parent `<section>` or `<article>` is a part, division, or volume, then keep all `<hgroup>` children.
		closest_parent_section_epub_type = closest_parent_section.get_attr("epub:type", True)
		if not closest_parent_section_epub_type or (closest_parent_section_epub_type and ("part" not in closest_parent_section_epub_type and "division" not in closest_parent_section_epub_type and "volume" not in closest_parent_section_epub_type)):
			# Else, if the closest parent `<section>` or `<article>` is a halftitlepage, then discard `<hgroup>` subtitles.
			if closest_parent_section_epub_type and "halftitlepage" in closest_parent_section_epub_type:
				for node in hgroup_element.xpath("./*[contains(@epub:type, 'subtitle')]"):
					node.remove()

			# Else, if the first child of the `<hgroup>` is a title, then also discard `<hgroup>` subtitles.
			# Note the `concat()` so that matching for `title` doesn't match `subtitle`.
			elif hgroup_element.xpath("./*[1][contains(concat(' ', @epub:type, ' '), ' title ')]"):
				for node in hgroup_element.xpath("./*[contains(@epub:type, 'subtitle')]"):
					node.remove()

		# Then after processing `<hgroup>`, the title becomes the 1st `<hgroup>` child; if there is a second `<hgroup>` child after processing, add a colon and space, then the text of the second `<hgroup>` child.
		try:
			title = regex.sub(r"\s+", " ", hgroup_element.xpath("./*[1]")[0].inner_text())
		except Exception as ex:
			raise se.InvalidSeEbookException("Couldn’t find title in [xhml]<hgroup>[/].") from ex

		subtitle = hgroup_element.xpath("./*[2]")
		if subtitle:
			subtitle_text = subtitle[0].inner_text()
			title += f": {subtitle_text}"

	else:
		# No `<hgroup>`s, so try to find the first `<h#>` element. The title becomes that element's inner text.
		h_elements = dom.xpath("/html/body/*[re:test(name(), '(article|section|nav)')][1]//*[re:test(name(), '^h[1-6]')][1]")

		if h_elements:
			h_element = h_elements[0]

			# Strip any endnote references first.
			for node in h_element.xpath("//*[contains(@epub:type, 'noteref')]"):
				node.remove()

			title = h_element.inner_text()

		else:
			# No `<h#>` elements found. Try to get the title from the `epub:type` of the deepest `<section>` or `<article>` that has no `<section>` or `<article>` siblings. (Note the parenthesis to match against `last()`).
			# This is to catch cases of `<section>`s nested for recomposability, so that we don't get `Part 1` instead of `Epigraph` (of part 1).
			top_level_wrappers = dom.xpath("(/html/body//*[name() = 'section' or name() = 'article' and count(preceding-sibling::*) + count(following-sibling::*) = 0])[last()]")

			if top_level_wrappers:
				top_level_wrapper = top_level_wrappers[0]

				# Only guess the title if there is a single value for `epub:type`.
				if top_level_wrapper.get_attr("epub:type"):
					# Get the first non-namespaced value as the title.
					for value in top_level_wrapper.get_attr("epub:type").split(" "):
						if value == "z3998:frontispiece":
							title = "Frontispiece"
							break

						if ":" not in value:
							title = titlecase(value.replace("-", " "))
							break

	# Remove odd spaces and word joiners.
	title = regex.sub(fr"[{se.NO_BREAK_SPACE}]", " ", title)
	title = regex.sub(fr"[{se.WORD_JOINER}{se.ZERO_WIDTH_SPACE}]", "", title)

	# Collapse spaces possibly introduced by whitespace nodes.
	# This matches all white space *except* hair space; note the double negation with uppercase `\S`.
	# See <https://stackoverflow.com/questions/3548949/how-can-i-exclude-some-characters-from-a-class>.
	title = regex.sub(fr"[^\S{se.HAIR_SPACE}]+", " ", title)

	# Unescape ampersands since we are returning a plain string, not XML.
	title = title.replace("&amp;", "&")

	return title

def generate_iso_timestamp(timestamp: datetime) -> str:
	"""
	Given a `datetime` in UTC, generate a string in the format `YYY-mm-ddTHH:ii:ssZ`.
	"""

	# Remove time zone.
	formatted_timestamp = regex.sub(r"\+.+", "", timestamp.isoformat())
	# Remove microseconds.
	formatted_timestamp = regex.sub(r"\.[0-9]+", "", formatted_timestamp) + "Z"

	return formatted_timestamp

def generate_colophon_timestamp(timestamp: datetime) -> str:
	"""
	Given a `datetime` in UTC, generate a "friendly" timestamp in HTML format for use in an S.E. colophon.
	"""

	# In the line below, we can't use `%l` (unpadded 12 hour clock hour) because it isn't portable to Windows.
	# Instead we use `%I` (padded 12 hour clock hour) and then do a string replace to remove leading zeros.
	formatted_timestamp = f"{timestamp:%B %e, %Y, %I:%M{se.NO_BREAK_SPACE}<abbr class=\"eoc\">%p</abbr>}".replace(" 0", " ")
	formatted_timestamp = regex.sub(r"\s+", " ", formatted_timestamp).replace("AM", "a.m.").replace("PM", "p.m.").replace(" <abbr", f"{se.NO_BREAK_SPACE}<abbr")

	return formatted_timestamp

def generate_epoch_timestamp(timestamp: datetime) -> str:
	"""
	Given a `datetime` in UTC, generate a Unix epoch timestamp (seconds since 1970-01-01T00:00:00Z) as an integer string.
	"""

	formatted_timestamp = str(int(timestamp.timestamp()))

	return formatted_timestamp

def _get_flattened_children(node: EasyXmlElement, allow_header: bool) -> list[EasyXmlElement]:
	"""
	Helper function for `find_unexpected_ids()`.

	Get a flat list of children that are not headers or sectioning elements, and return a list of those nodes.

	In other words, input like this:

	```html
	<section>
		<p></p>
		<blockquote>
			<p></p>
		</blockquote>
		<p></p>
	</section>
	```

	Would result in this flat list:

	p
	blockquote
	p
	p

	"""

	result: list[EasyXmlElement] = []
	sectioning_elements = ["section", "article", "figure", "nav", "hgroup"]

	if not allow_header:
		sectioning_elements.append("header")

	for child in node.children:
		is_endnote = False
		is_glossdef = False
		is_endnote = child.tag == "li" and len(child.xpath("./parent::ol/parent::section[re:test(@epub:type, '\\bendnotes\\b')]"))
		is_glossdef = "glossdef" in child.get_attr("epub:type")

		if child.tag not in sectioning_elements and not is_endnote and not is_glossdef:
			result.append(child)
			result += _get_flattened_children(child, allow_header)

	return result

def find_unexpected_ids(dom: EasyXmlTree, no_endnotes: bool = False) -> list[tuple[EasyXmlElement, str]]:
	"""
	Given a DOM tree, return a list of tuples containing nodes and their expected ID attributes.

	Only nodes with unexpected IDs are returned.

	INPUTS
	dom: An `EasyXmlTree`
	no_endnotes: A boolean indicating whether endnotes are examined; by default they are.

	OUTPUTS
	A list of tuples of (node, expected_id)
	"""

	dom_copy = deepcopy(dom)
	replacements: list[tuple[EasyXmlElement, str]] = []

	# Remove `noteref`s as they have their own ID rules.
	for node in dom_copy.xpath("/html/body//*[contains(@epub:type, 'noteref')]"):
		node.remove()

	# The `build-ids` command has an option to exclude endnotes; if true, then remove endnotes as well.
	if no_endnotes:
		for node in dom_copy.xpath("/html/body//section[re:test(@epub:type, '\\bendnotes\\b')]/ol"):
			node.remove()

	# IDs are set to `{closest_parent_sectioning_element_id}-{tag_name}-{n}`.
	# Lines of poetry are set to `{closest_poem_sectioning_element_id}-line-{n}`.
	# Notes:
	# 1. Endnotes count as their own sectioning elements for the purposes of assigning IDs.
	# 2. Exclude glossaries, as IDs there should be related to the glossterm somehow.
	# 3. Exclude `<p>` children of `<hgroup>` as they are really titles and not `<p>` per se.
	line_number = 0
	endnote_number = 0
	container_poem_section_id = ""
	for section in dom_copy.xpath("/html/body//*[@id and (name() = 'section' or name() = 'article' or (name() = 'li' and ./parent::ol/parent::section[re:test(@epub:type, '\\bendnotes\\b')] ))]"):
		counts: dict[str, int] = defaultdict(int)
		is_poem = bool(section.xpath("./ancestor-or-self::*[contains(@epub:type, 'z3998:poem')]"))
		section_id = section.get_attr("id")
		allow_header = not is_poem

		section_epub_type = section.get_attr("epub:type", True)
		if section_epub_type:
			# If this section is a poem or an endnotes container, reset the counters.
			if "z3998:poem" in section_epub_type:
				line_number = 0
				container_poem_section_id = section_id
				allow_header = False

			if "endnotes" in section_epub_type:
				endnote_number = 0

		# If this section is an endnote, increment the note number and check the ID right now.
		if section.xpath("./parent::ol/parent::section[re:test(@epub:type, '\\bendnotes\\b')]"):
			endnote_number = endnote_number + 1
			expected_id = f"note-{endnote_number}"

			if section_id != expected_id:
				replacements.append((section, expected_id))

		for node in _get_flattened_children(section, allow_header):
			counts[node.tag] += 1

			# If the line is a line of poetry, increment the line count.
			if is_poem and node.tag == "span" and node.parent and node.parent.tag == "p":
				line_number = line_number + 1

			id_attr = node.get_attr("id", True)
			# If the element has an ID attribute and it's not an endnote node.
			if id_attr:
				expected_id = id_attr

				# `<dt>`s have an `id` attribute set to their defining word.
				if node.tag == "dt":
					dfn = node.xpath("./dfn")
					if dfn:
						expected_id = make_url_safe(dfn[0].inner_text())

				# All other elements.
				else:
					expected_id = f"{section_id}-{node.tag}-{counts[node.tag]}"

					if is_poem and node.tag == "span" and node.parent and node.parent.tag == "p":
						expected_id = f"{container_poem_section_id}-line-{line_number}"

				if id_attr != expected_id:
					replacements.append((node, expected_id))

	return replacements

def escape_xml(xml: str) -> str:
	"""
	Escape a string for use in XML.
	"""

	return xml.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")

def format_list(items: list[str]) -> str:
	"""
	Given a list of strings, return a string like `item1, item2, and item3`.
	"""

	output = ""
	i = 0
	for item in items:
		output += item

		if i == 0 and len(items) == 2:
			output += " and "
		elif i == len(items) - 2:
			output += ", and "
		elif i < len(items) - 1:
			output += ", "

		i = i + 1

	return output
