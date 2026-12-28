#!/usr/bin/env python3
"""
Contains the `LintMessage` class and the `SeEpub.Lint()` function, which is broken out of the `SeEpub` class for readability and maintainability.

Strictly speaking, `SeEpub.Lint()` should be a class member of `SeEpub`. But the function is very big and it makes editing easier to put in a separate file.
"""

from bisect import bisect_right
from collections import defaultdict
from copy import deepcopy
from dataclasses import dataclass
import csv
import fnmatch
from html import unescape
import os
from pathlib import Path
import importlib.resources
from typing import TYPE_CHECKING, cast
from urllib.parse import urlsplit
from unidecode import unidecode

import cssutils
from PIL import Image, UnidentifiedImageError
import regex
import tinycss2.parser
import tinycss2.serializer
from tinycss2.ast import AtRule, Comment, Declaration, FunctionBlock, IdentToken, LiteralToken, Node, ParenthesesBlock, QualifiedRule, WhitespaceToken
from rich.markup import escape
from natsort import natsorted, ns
from lxml import etree

import se
import se.easy_xml
import se.formatting
import se.images
import se.spelling
import se.typography
from se.easy_xml import EasyXmlElement, EasyXmlTree

if TYPE_CHECKING:
	from se.se_epub import SeEpub # Import under type checking guard to prevent circular import error.

SE_VARIABLES = [
	"IDENTIFIER",
	"SE_SLUG",
	"TITLE",
	"TITLE_SORT",
	"SUBJECT_1",
	"SUBJECT_2",
	"SUBJECT_1_LCSH_ID",
	"SUBJECT_2_LCSH_ID",
	"TAG",
	"ABSTRACT",
	"DESCRIPTION",
	"LANG",
	"TRANSCRIPTION_URL",
	"TRANSCRIPTION_SOURCE",
	"PAGE_SCANS_URL",
	"PRODUCTION_NOTES",
	"EBOOK_WIKI_URL",
	"VCS_URL",
	"AUTHOR_NAME",
	"AUTHOR_SORT",
	"AUTHOR_FULL_NAME",
	"AUTHOR_WIKI_URL",
	"AUTHOR_NACOAF_URI",
	"TRANSLATOR_NAME",
	"TRANSLATOR_SORT",
	"TRANSLATOR_WIKI_URL",
	"TRANSLATOR_NACOAF_URI",
	"COVER_ARTIST_NAME",
	"COVER_ARTIST_SORT",
	"COVER_ARTIST_WIKI_URL",
	"COVER_ARTIST_NACOAF_URI",
	"ILLUSTRATOR_NAME",
	"ILLUSTRATOR_SORT",
	"ILLUSTRATOR_WIKI_URL",
	"ILLUSTRATOR_NACOAF_URI",
	"TRANSCRIBER",
	"TRANSCRIBER_SORT",
	"TRANSCRIBER_URL",
	"PRODUCER_NAME",
	"PRODUCER_URL",
	"PRODUCER_SORT",
	"CONTRIBUTOR_ID",
	"CONTRIBUTOR_NAME",
	"CONTRIBUTOR_SORT",
	"CONTRIBUTOR_FULL_NAME",
	"CONTRIBUTOR_WIKI_URL",
	"CONTRIBUTOR_NACOAF_URI",
	"CONTRIBUTOR_MARC",
	# Colophon-specific.
	"YEAR",
	"ORIGINAL_LANGUAGE",
	"TRANSLATION_YEAR",
	"TRANSCRIPTION_YEAR",
	"TRANSCRIBER_1_NAME",
	"TRANSCRIBER_2_NAME",
	"PAINTING"
]

ABBR_REQUIRING_STYLES = ["se:era", "se:temperature", "z3998:acronym"]

# See <https://www.w3.org/TR/epub-ssv-11/>.
EPUB_SEMANTIC_VOCABULARY = ["abstract", "acknowledgments", "afterword", "antonym-group", "appendix", "aside", "assessment", "backlink", "backmatter", "balloon", "bibliography", "biblioref", "bodymatter", "chapter", "colophon", "concluding-sentence", "conclusion", "condensed-entry", "contributors", "copyright-page", "cover", "covertitle", "credit", "credits", "dedication", "def", "dictentry", "dictionary", "division", "endnotes", "epigraph", "epilogue", "errata", "etymology", "example", "figure", "footnote", "footnotes", "foreword", "frontmatter", "fulltitle", "glossary", "glossdef", "glossref", "glossterm", "gram-info", "halftitle", "halftitlepage", "idiom", "imprimatur", "imprint", "index", "index-editor-note", "index-entry", "index-entry-list", "index-group", "index-headnotes", "index-legend", "index-locator", "index-locator-list", "index-locator-range", "index-term", "index-term-categories", "index-term-category", "index-xref-preferred", "index-xref-related", "introduction", "keyword", "landmarks", "learning-objective", "learning-resource", "list", "list-item", "loa", "loi", "lot", "lov", "noteref", "notice", "other-credits", "page-list", "pagebreak", "panel", "panel-group", "part", "part-of-speech", "part-of-speech-group", "part-of-speech-list", "phonetic-transcription", "phrase-group", "phrase-list", "preamble", "preface", "prologue", "pullquote", "qna", "revision-history", "sense-group", "sense-list", "sound-area", "subtitle", "synonym-group", "table", "table-cell", "table-row", "text-area", "tip", "title", "titlepage", "toc", "topic-sentence", "tran", "tran-info", "volume"]

# See <https://www.daisy.org/z3998/2012/vocab/structure/>.
Z3998_SEMANTIC_VOCABULARY = ["abbreviations", "acknowledgments", "acronym", "actor", "afterword", "alteration", "annoref", "annotation", "appendix", "article", "aside", "attribution", "author", "award", "backmatter", "bcc", "bibliography", "biographical-note", "bodymatter", "cardinal", "catalogue", "cc", "chapter", "citation", "clarification", "collection", "colophon", "commentary", "commentator", "compound", "concluding-sentence", "conclusion", "continuation", "continuation-of", "contributors", "coordinate", "correction", "covertitle", "currency", "decimal", "decorative", "dedication", "diary", "diary-entry", "discography", "division", "drama", "dramatis-personae", "editor", "editorial-note", "email", "email-message", "epigraph", "epilogue", "errata", "essay", "event", "example", "family-name", "fiction", "figure", "filmography", "footnote", "footnotes", "foreword", "fraction", "from", "frontispiece", "frontmatter", "ftp", "fulltitle", "gallery", "general-editor", "geographic", "given-name", "glossary", "grant-acknowledgment", "grapheme", "halftitle", "halftitle-page", "help", "homograph", "http", "hymn", "illustration", "image-placeholder", "imprimatur", "imprint", "index", "initialism", "introduction", "introductory-note", "ip", "isbn", "keyword", "letter", "loi", "lot", "lyrics", "marginalia", "measure", "mixed", "morpheme", "name-title", "nationality", "non-fiction", "nonresolving-citation", "nonresolving-reference", "note", "noteref", "notice", "orderedlist", "ordinal", "organization", "other-credits", "pagebreak", "page-footer", "page-header", "part", "percentage", "persona", "personal-name", "pgroup", "phone", "phoneme", "photograph", "phrase", "place", "plate", "poem", "portmanteau", "postal", "postal-code", "postscript", "practice", "preamble", "preface", "prefix", "presentation", "primary", "product", "production", "prologue", "promotional-copy", "published-works", "publisher-address", "publisher-note", "publisher-logo", "range", "ratio", "rearnote", "rearnotes", "recipient", "recto", "reference", "republisher", "resolving-reference", "result", "role-description", "roman", "root", "salutation", "scene", "secondary", "section", "sender", "sentence", "sidebar", "signature", "song", "speech", "stage-direction", "stem", "structure", "subchapter", "subject", "subsection", "subtitle", "suffix", "surname", "taxonomy", "tertiary", "text", "textbook", "t-form", "timeline", "title", "title-page", "to", "toc", "topic-sentence", "translator", "translator-note", "truncation", "unorderedlist", "valediction", "verse", "verso", "v-form", "volume", "warning", "weight", "word"]

# See <https://standardebooks.org/vocab/1.0>.
SE_SEMANTIC_VOCABULARY = ["bridgehead", "collection", "compass", "compound", "diary", "diary.dateline", "era", "image", "image.color-depth", "image.color-depth.black-on-transparent", "image.style.realistic", "image.color-depth.default-on-transparent", "label", "letter", "letter.dateline", "name", "name.person", "name.person.full-name", "name.person.pen-name", "name.vehicle", "name.vehicle.airplane", "name.vehicle.auto", "name.vehicle.train", "name.vessel", "name.vessel.boat", "name.vessel.ship", "name.publication", "name.publication.book", "name.publication.essay", "name.publication.journal", "name.publication.newspaper", "name.publication.magazine", "name.publication.pamphlet", "name.publication.paper", "name.publication.play", "name.publication.poem", "name.publication.short-story", "name.music", "name.music.opera", "name.music.song", "name.visual-art", "name.visual-art.engraving", "name.visual-art.film", "name.visual-art.illustration", "name.visual-art.painting", "name.visual-art.photograph", "name.visual-art.sculpture", "name.visual-art.typeface", "name.broadcast", "name.broadcast.television-show", "name.legal-case", "novel", "novella", "publication-notes", "short-story", "sic", "temperature"]

SE_GENRES = ["Adventure", "Autobiography", "Biography", "Children’s", "Comedy", "Drama", "Fantasy", "Fiction", "Horror", "Memoir", "Mystery", "Nonfiction", "Philosophy", "Poetry", "Satire", "Science Fiction", "Shorts", "Spirituality", "Tragedy", "Travel"]
IGNORED_CLASSES = ["continued", "dl2", "dl3", "elision", "eoc", "full-page", "inline", "together", "telegram"]
BINARY_IMAGE_EXTENSIONS = [".bmp", ".gif", ".jp2", ".jpg", ".jpeg", ".png", ".tif", ".tiff", ".webp", ".xcf"]
BINARY_OTHER_EXTENSIONS = [".mp3", ".mp4", ".ogg", ".ttf", ".otf", ".woff", ".woff2", ".epub"]
IGNORED_FILENAMES = ["colophon.xhtml", "titlepage.xhtml", "imprint.xhtml", "uncopyright.xhtml", "toc.xhtml", "loi.xhtml"]
SPECIAL_FILES = ["colophon", "endnotes", "imprint", "loi"]

def _file_matches_template(template_file_path: Path, file_path: Path) -> bool:
	"""
	Compare a file to a template regardless of whether either file uses Windows line endings.
	"""

	return template_file_path.read_bytes().replace(b"\r\n", b"\n") == file_path.read_bytes().replace(b"\r\n", b"\n")

# These are partly defined in <semos://1.0.0/8.10.9.2>.
INITIALISM_EXCEPTIONS = ["G", # As in `G-Force`.
			"1D", "2D", "3D", "4D", # As in `n-dimensional`.
			"MS.", "MSS.", # Manuscript(s).
			"MM.",	# Messiuers.
			"κ.τ.λ.", # `etc.` in Greek, and we don't match Greek characters.
			"TV",
			"AC", "DC", # Electrical current.
			"AFL", "CIO", "IBM", "UEW" # 20th-century brand marks stylized without periods.
]

"""
POSSIBLE BBCODE TAGS
See the `se.print_error()` function for a comprehensive list of allowed codes.

LIST OF ALL SE LINT MESSAGES

CSS
"c-001", "Illegal selector. [hint]Hint: Applying [css-selector]:first-of-type[/], [css-selector]:last-of-type[/], [css-selector]:nth-of-type[/] [css-selector]:nth-last-of-type[/], or [css-selector]:only-of-type[/] to [css-selector]*[/] isn’t implemented in the SE toolset. Instead of targeting [css-selector]*[/], target an element, like [css-selector]p[/]. Remember that [css-selector]*[/] may be implicit.[/hint]"
"c-002", "Unused CSS selectors."
"c-003", "[css-selector]\\[xml|attr][/] selector in CSS, but no XML namespace declared. [hint]Hint: Add [css]@namespace xml \"http://www.w3.org/XML/1998/namespace\";[/] to the top of this CSS file.[/hint]"
"c-004", "Illegal [css-property]border-color[/] specified on element."
"c-005", "Illegal [css]white-space: nowrap;[/] applied to [css-selector]abbr[/] selector."
"c-006", "Semantic found, but missing corresponding style CSS style."
"c-007", "Illegal CSS property. [hint]Hint: Place exotic CSS properties inside [css]@supports()[/] blocks and ensure rendering is acceptable when that CSS is inactive.[/hint]"
"c-008", "CSS class only used once. [hint]Hint: Craft a selector instead of a single-use class.[/hint]"
"c-009", "Duplicate CSS selectors. [hint]Hint: Duplicates are only acceptable if overriding S.E. base styles.[/hint]"
"c-010", "[xhtml]<footer>[/] missing [css]margin-top: 1em; text-align: VALUE;[/]. [hint]Hint: [css-property]text-align[/] is usually set to [val]right[/].[/hint]"
"c-011", "Element with [css]text-align: center;[/] but [css-property]text-indent[/] is [val]1em[/]."
"c-012", "Sectioning element without heading content, and without [css]margin-top: 20vh;[/]."
"c-013", "Element with margin or padding not in increments of [css].5em[/]."
"c-014", "[xhtml]<table>[/] element without explicit margins. [hint]Hint: Most tables need [css]margin: 1em;[/] or [css]margin: 1em auto 1em auto;[/].[/hint]"
"c-015", "Element after or containing [val]z3998:salutation[/] semantic doesn’t have [css]text-indent: 0;[/]."
"c-016", "Illegal [css]text-align: left;[/]. [hint]Hint: use [css]text-align: initial;[/] instead.[/hint]"
"c-017", "Element with [val]z3998:postscript[/] semantic, but without [css]margin-top: 1em;[/]."
"c-018", "Element with [val]z3998:postscript[/] semantic, but without [css]text-indent: 0;[/]."
"c-019", "Element with [val]z3998:signature[/] semantic, but without [css]font-variant: small-caps;[/] or [css]font-style: italic;[/]."
"c-020", "Multiple [xhtml]<article>[/]s or [xhtml]<section>[/]s in file, but missing [css]break-after: page;[/]."
"c-021", "Element with [css]font-style: italic;[/], but child [xhtml]<i>[/] or [xhtml]<em>[/] doesn’t have [css]font-style: normal;[/]. [hint]Hint: Italics within italics are typically set in Roman for contrast; if that’s not the case here, can [xhtml]<i>[/] be removed while still preserving italics and semantic inflection?[/hint]"
"c-022", "Illegal [val]rem[/] unit. [hint]Hint: use [val]em[/] instead.[/hint]"
"c-023", "Illegal unit used to set [css-property]font-size[/]. [hint]Hint: Use [val]em[/] units.[/hint]"
"c-024", "Illegal unit used to set [css-property]line-height[/]. [hint]Hint: [css-property]line-height[/] is set without any units.[/hint]"
"c-025", "Illegal percent unit used to set [css-property]height[/] or positioning property. [hint]Hint: Use [val]vh[/] to specify vertical-oriented properties like [css-property]height[/] or [css-property]position[/].[/hint]"
"c-026", "Table that appears to be listing numbers, but without [css]font-variant-numeric: tabular-nums;[/]."
"c-027", "Illegal [css-property]font-size[/] below [val]1[/]."
"c-028", "Illegal CSS selector. [hint]Hint: Place exotic CSS selectors inside [css]@supports selector()[/] blocks and ensure rendering is acceptable when that CSS is inactive.[/hint]"
"c-029", "CSS pseudo-element prefixed with only one [css-selector]:[/]."
"c-030", "Illegal CSS function. [hint]Hint: Place CSS functions inside [css]@supports()[/] blocks and ensure rendering is acceptable when that CSS is inactive.[/hint]"

FILESYSTEM
"f-001", "Illegal file or directory."
"f-002", "Missing expected file or directory."
"f-003", "File doesn’t match template."
"f-004", "MusicXML files must end in [path].musicxml[/]."
"f-005", "File not listed in manifest."
"f-007", "File not listed in [xml]<spine>[/]."
"f-008", "Filename isn’t URL-safe."
"f-009", "Illegal leading [text]0[/] in filename."
"f-010", "Problem decoding file as utf-8."
"f-011", "JPEG files must end in [path].jpg[/]."
"f-012", "TIFF files must end in [path].tif[/]."
"f-013", "Glossary search key map must be named [path]glossary-search-key-map.xml[/]."
"f-015", "Filename doesn’t match [attr]@id[/] attribute of primary [xhtml]<section>[/] or [xhtml]<article>[/]. [hint]Hint: [attr]@id[/] attributes don’t include the file extension.[/hint]"
"f-016", "Image more than 1.5MB in size."
"f-017", f"[path][link=file://{self.path / 'images/cover.jpg'}]cover.jpg[/][/] must be exactly {se.COVER_WIDTH} × {se.COVER_HEIGHT}."
"f-018", "Image greater than 4,000,000 pixels square in dimension."
"f-019", "[path].png[/] file without transparency. [hint]Hint: If an image doesn’t have transparency, it should be saved as a [path].jpg[/].[/hint]"
UNUSEDvvvvvvvvvvvvvvvvvvvvvvvvvvvvvvvvvvvvvvvvvvvvvvvvvvvvvvvv
"f-006", ""
"f-014", ""


METADATA
"m-001", "Non-canonical Faded Page URL. Expected: [url]https://www.fadedpage.com/showbook.php?pid=<BOOK-ID>[/]."
"m-002", "Non-canonical Project Gutenberg Canada URL. Expected: [url]https://gutenberg.ca/<PATH>/<FILENAME>.html[/]."
"m-003", "Bare URL without trailing slash."
"m-004", "Non-canonical Google Books URL. Expected: [url]https://books.google.com/books?id=<BOOK-ID>[/]."
"m-005", "Non-canonical HathiTrust URL. Expected: [url]https://catalog.hathitrust.org/Record/<BOOK-ID>[/]."
"m-006", "Non-canonical Project Gutenberg URL. Expected: [url]https://www.gutenberg.org/ebooks/<BOOK-ID>[/] or [url]https://www.gutenberg.org/[/]."
"m-007", "Non-canonical Internet Archive URL. Expected: [url]https://archive.org/details/<BOOK-ID>[/]."
"m-008", "Non-canonical Library of Congress Name Authority URI. Expected: [url]https://id.loc.gov/authorities/names/<IDENTIFIER>.html[/]."
"m-009", "Unexpected value for [attr]@href[/] attribute in [xml]<link rel=\"schema:codeRepository\">[/] element."
"m-010", "Invalid [attr]@refines[/] attribute value."
"m-011", "Subtitle in metadata, but no expanded title element."
"m-012", "Non-typogrified character in [xml]<dc:title>[/] element."
"m-013", "Non-typogrified character in [xml]<meta property=\"schema:abstract\">[/] element."
"m-014", "Non-typogrified character in [xml]<dc:description>[/] element."
"m-015", "Contents of [xml]<dc:description>[/] are not valid XHTML."
"m-016", "[xml]<dc:description>[/] must contain an escaped XHTML fragment beginning with [xhtml]<p>[/]."
"m-017", "Illegal [xml]<!\\[CDATA\\[[/]. [hint]Hint: Run [command]se[/] [subcommand]clean[/] to canonicalize [xml]<!\\[CDATA\\[[/] elements.[/hint]"
"m-018", "HTML entities found. [hint]Hint: Use Unicode equivalents instead.[/hint]"
"m-019", "Illegal em dash in [xml]<dc:subject>[/] element. [hint]Hint: Use [text]--[/].[/hint]"
"m-020", "Illegal value for [xml]<meta property=\"schema:genre\">[/] element."
"m-021", "No [xml]<meta property=\"schema:genre\">[/] element found."
"m-022", "Empty element in metadata."
"m-023", "Unexpected value for [xml]<dc:identifier>[/] element."
"m-024", "[xml]<meta property=\"schema:alternateName\">[/] property identical to regular name. [hint]Hint: If the two are identical, then the full name [xml]<meta>[/] element must be removed.[/hint]"
"m-025", "Translator found in metadata, but no [text]translated from LANG[/] block in colophon."
"m-026", "Non-canonical Wikipedia URL. Expected: [url]https://en.wikipedia.org/wiki/<ARTICLE-ID>[/]."
"m-027", "[val]se:short-story[/] semantic inflection found, but no [val]schema:genre[/] with the value of [val]Shorts[/]."
"m-028", "Images found in ebook, but no [val]schema:accessMode[/] property set to [val]visual[/] in metadata."
"m-029", "Images found in ebook, but no [val]schema:accessibilityFeature[/] property set to [val]alternativeText[/] in metadata."
"m-030", "[val]introduction[/] semantic inflection found, but no MARC relator [val]win[/] (Writer of introduction)."
"m-031", "[val]preface[/] semantic inflection found, but no MARC relator [val]wpr[/] (Writer of preface)."
"m-032", "[val]afterword[/] semantic inflection found, but no MARC relator [val]waw[/] (Writer of afterword)."
"m-033", "[val]endnotes[/] semantic inflection found, but no MARC relator [val]ann[/] (Annotator)."
"m-034", "[val]loi[/] semantic inflection found, but no MARC relator [val]ill[/] (Illustrator) or [val]pht[/] (Photographer)."
"m-035", "Unexpected S.E. identifier in colophon."
"m-036", "Variable not replaced with value."
"m-037", "Expected transcription/page scan source link not found."
"m-038", "[val]schema:accessMode[/] property set to [val]visual[/], but no images in ebook."
"m-039", "[xml]<file>[/] element with duplicate [attr]@path[/] attribute value."
"m-040", "Images found in ebook, but no [attr]@role[/] property set to [val]wat[/] in metadata for the writer of the alt text."
"m-041", "Hathi Trust link text must be exactly [text]HathiTrust Digital Library[/]."
"m-042", "[xml]<manifest>[/] element doesn’t match expected structure."
"m-043", "Non-canonical Wayback Machine URL. Expected: [url]https://web.archive.org/web/<DATE>/<ARCHIVED-URL>[/]."
"m-044", "Possessive [text]’[/] or [text]’s[/] outside of [xhtml]<a>[/] element in [xml]<dc:description>[/]."
"m-045", "Heading not found in the ToC."
"m-046", "[xml]<file>[/] element contains wildcard, but [xml]<ignore>[/] child specifies a line number."
"m-047", "Illegal path. [hint]Hint: Ignoring [path]*[/] is too general; target specific files.[/hint]"
"m-048", "Unused ignore rule."
"m-049", "No rules in ignore file. [hint]Hint: Delete the file if there are no rules.[/hint]"
"m-050", "Non-typogrified character in [xml]<meta property=\"file-as\" refines=\"#title\">[/] element."
"m-051", "Missing expected element in metadata."
"m-052", "[xml]<dc:title>[/] element contains numbers, but no [xml]<meta property=\"dcterms:alternative\" refines="#title"> element in metadata."
"m-053", "[xml]<meta property=\"schema:genre\">[/] elements not in alphabetical order."
"m-054", "Non-canonical Standard Ebooks URL. Expected: [url]https://standardebooks.org/ebooks/<AUTHOR>/<TITLE>\\[/<CONTRIBUTOR> ...][/]. [hint]Hint: No trailing slash.[/hint]"
"m-055", "[xml]<meta property=\"schema:abstract\">[/] element doesn’t end with a period."
"m-056", "Author name present in [xml]<dc:description>[/] element, but the first instance of their name isn’t linked to their S.E. author page."
"m-057", "Illegal [attr]@xml:lang[/] attribute in [xml]<dc:description>[/] element. [hint]Hint: [attr]@xml:lang[/] should be [attr]@lang[/].[/hint]"
"m-058", "[val]schema:genre[/] that implies other [val]schema:genre[/]. [hint]Hint: Remove the [val]schema:genre[/] that is implied.[/hint]"
"m-059", "Link found in colophon, but missing matching [xhtml]<dc:source>[/] element in metadata."
"m-060", "Non-canonical Google Books URL. Expected: [url]https://www.google.com/books/edition/<BOOK-NAME>/<BOOK-ID>[/]."
"m-061", "Link must be preceded by [text]the[/]."
"m-063", "Cover image has not been built."
"m-062", "[xml]<dc:title>[/] element missing matching [xml]<meta property=\"file-as\">[/] element."
"m-064", "S.E. ebook linked in [xml]<dc:description>[/] but not italicized."
"m-065", "Word count in metadata doesn’t match actual word count."
"m-066", "Subject identifiers must be IDs and not URLs."
"m-067", "Non-S.E. link in [xml]<dc:description>[/]."
"m-068", "[xml]<dc:title>[/] element missing matching [xml]<meta property=\"title-type\">[/] element."
"m-069", "[text]comprised of[/] in metadata. [hint]Hint: Is there a better phrase to use here?[/hint]"
"m-070", "Glossary entries not present in the text:"
"m-071", "Contributor name must be [text]VALUE[/]."
"m-072", "Translator found in metadata, but no translation year in colophon."
"m-073", "Anonymous contributor values must be exactly [text]Anonymous[/]."
"m-074", "Multiple transcriptions found in metadata, but no link to [text]EBOOK_URL#transcriptions[/]."
"m-075", "Multiple page scans found in metadata, but no link to [text]EBOOK_URL#page-scans[/]."
"m-076", "Non-canonical Project Gutenberg Australia URL. Expected: [url]https://www.gutenberg.net.au/<PATH>/<FILENAME>.html[/] or [url]https://www.gutenberg.net.au/[/]."
"m-077", "MathML found in ebook, but no [val]schema:accessibilityFeature[/] properties set to [val]MathML[/] and [val]describedMath[/] in metadata."
"m-078", "Nobel Prize strings must read [text]Nobel Prize in ...[/]."
"m-079", "Ebook looks like a collection, but no [xml]<meta property=\"schema:additionalType\">http://schema.org/Collection</meta>[/] element in metadata."
"m-081", "When a work was published or completed between a range of years, the text must be [text]between year1 and year2[/]."
"m-083", "[xhtml]<meta property=\"title-type\">[/] element without sibling element with contents of [val]main[/], [val]subtitle[/], [val]expanded[/], or [val]short[/]."
"m-084", "Empty file. [hint]Hint: Empty files should be deleted..[/hint]"
"m-085", "Non-canonical PGDP URL. Expected: [url]https://www.pgdp.net/[/]."
"m-086", "[val]foreword[/] semantic inflection found, but no MARC relator [val]wfw[/] (Writer of foreword)."
"m-087", "MARC relators not in alphabetical order."
"m-088", "[xhtml]<ignore>[/] element ignores a specific line, but a sibling [xhtml]<ignore>[/] element ignores the entire file."
"m-089", "Ignore rule ignores the same line more than once."
"m-090", "[val]dedication[/] semantic inflection found, but no MARC relator [val]dto[/] (Dedicator)."
"m-091", "Possibly misspelled MARC relator found."
"m-092", "MusicXML files found, but no MARC relator [val]mcp[/] (Music copyist)."
"m-093", "A single contributor has multiple [val]schema:sameAs[/] URLs to the same site."
"m-094", "[xml]<dc:description>[/] contains illegal element or attribute. [hint]Hint: Only [xhtml]<p>[/], [xhtml]<i>[/], [xhtml]<em>[/], [xhtml]<b>[/], [xhtml]<strong>[/], [xhtml]<u>[/], [xhtml]<s>[/], [xhtml]<a>[/] with [attr]@href[/], and [attr]@lang[/] are allowed.[/hint]"
"m-095", "[val]schema:genre[/] is [val]Drama[/], but no [val]z3998:drama[/] element."
"m-096", "Whitespace around [text]--[/] in LCSH [xml]<dc:subject>[/] element."
"m-097", "Illegal [attr]@xml:lang[/] attribute on [xml]<meta property=\"alternate-script\">[/] element."
"m-098", "[xml]<dc:contributor>[/] or [xml]<dc:creator>[/] element missing a MARC role."
"m-099", "A single contributor has multiple NACOAF URLs."
"m-100", "A single contributor has multiple Wikipedia URLs."
"m-101", "[attr]@refines[/] attribute must start with [val]#[/]."
"m-102", "Illegal family name suffix formatting. [hint]Hint: Family name suffixes should be listed as [text]NAME ABBREVIATED_SUFFIX[/], e.g. [text]John Doe Jr.[/].[/]"
"m-103", "Illegal honorific in contributor name."
"m-105", "Contributor missing [xml]<meta property=\"file-as\">[/] element."
"m-106", "[xml]<meta>[/] element refines an ID outside its contributor block."
"m-107", "Contributor has a [val]schema:url[/] or [val]schema:sameAs[/] element in the metadata but isn’t linked in the colophon, or vice versa."
"m-108", "[val]schema:sameAs[/] URL not pointing to [url]https://en.wikipedia.org/[/] or [url]https://id.loc.gov/[/]. [hint]Hint: Other URLs should be [val]schema:url[/].[/hint]"
"m-109", "Non-canonical GitHub URL. [hint]Hint: URLs must start with [url]https://github.com/[/] and have no trailing slash.[/hint]"
UNUSEDvvvvvvvvvvvvvvvvvvvvvvvvvvvvvvvvvvvvvvvvvvvvvvvvvvvvvvvv
"m-080", ""
"m-082", ""
"m-104", ""

SEMANTICS & CONTENT
"s-001", "Illegal numeric entity."
"s-002", "Lowercase letters in cover. [hint]Hint: Cover text must be all uppercase.[/hint]"
"s-003", "Lowercase letters in titlepage. [hint]Hint: Titlepage text must be all uppercase except [text]translated by[/] and [text]illustrated by[/].[/hint]"
"s-004", "[xhtml]<img>[/] element missing [attr]@alt[/] attribute."
"s-005", "Nested [xhtml]<blockquote>[/] element."
"s-006", "Poem or verse [xhtml]<p>[/] (stanza) without [xhtml]<span>[/] (line) element."
"s-007", "Element requires at least one block-level child."
"s-008", "[xhtml]<br/>[/] element found before closing tag of block-level element."
"s-009", "[xhtml]<hgroup>[/] element with only one child."
"s-010", "Empty element. [hint]Hint: Use [xhtml]<hr/>[/] for thematic breaks if appropriate.[/hint]"
"s-011", "Element without [attr]@id[/] attribute."
"s-012", "Illegal [xhtml]<hr/>[/] as last child."
"s-013", "Illegal [xhtml]<pre>[/] element."
"s-014", "[xhtml]<br/>[/] after block-level element."
"s-015", "Element has [val]subtitle[/] semantic, but without a sibling having a [val]title[/] semantic."
"s-016", "Incorrect [text]the[/] before Google Books link."
"s-017", "Illegal [xhtml]<m:mfenced>[/]. [hint]Hint: Use [xhtml]<m:mrow><m:mo fence=\"true\">(</m:mo>...<m:mo fence=\"true\">)</m:mo></m:mrow>[/].[/hint]"
"s-018", "[xhtml]<img>[/] element with [attr]@id[/] attribute. [hint]Hint: [attr]@id[/] attributes go on parent [xhtml]<figure>[/] elements. Images that are inline (i.e. that do not have a parent [xhtml]<figure>[/]) do not have [attr]@id[/] attributes.[/hint]"
"s-019", "[xhtml]<h#>[/] element with [attr]@id[/] attribute. [hint]Hint: [xhtml]<h#>[/] elements should be wrapped in [xhtml]<section>[/] elements, which should hold the [attr]@id[/] attribute.[/hint]"
"s-020", "Frontmatter found, but no half title page."
"s-021", "Unexpected value for [xhtml]<title>[/] element. [hint]Hint: Beware hidden Unicode characters![/hint]"
"s-022", "SVG [xhtml]<title>[/] element doesn’t match its [xhtml]<img>[/] [attr]@alt[/] attribute text."
"s-023", "Title not correctly titlecased."
"s-024", "Entirely non-English header set in italics. [hint]Hint: Don’t use italics, and put the [attr]@xml:lang[/] attribute on the [xhtml]<h#>[/] element.[/hint]"
"s-025", "Illegal scare quotes or ending punctuation in title of media. [hint]Hint: surrounding punctuation isn’t a part of a title.[/hint]"
"s-026", "Invalid Roman numeral."
"s-027", "[xhtml]<title>[/] element missing."
"s-028", "[xhtml]<title>[/] elements in cover SVG and titlepage SVG don’t match."
"s-029", "Section with [attr]@data-parent[/] attribute, but no section having that [attr]@id[/] in ebook."
"s-030", "[xhtml]<em>[/] outside of quotation marks."
"s-031", "Duplicate value in [attr]@epub:type[/] attribute."
"s-032", "Invalid value for [attr]@epub:type[/] attribute."
"s-033", "[attr]@xml:lang[/] value on [xhtml]<html>[/] element doesn’t match language set in metadata."
"s-034", "Semantic used from the z3998 vocabulary, but the same semantic exists in the EPUB vocabulary."
"s-035", "Endnote containing only [xhtml]<cite>[/]."
"s-036", "No [val]frontmatter[/] semantic inflection for what looks like a frontmatter file."
"s-037", "No [val]backmatter[/] semantic inflection for what looks like a backmatter file."
"s-038", "Illegal asterism. [hint]Hint: Section/scene breaks must be defined by an [xhtml]<hr/>[/] element.[/hint]"
"s-039", "[text]Ibid[/] in endnotes. [hint]Hint: “Ibid” means “The previous reference” which is meaningless with popup endnotes[/hint]"
"s-040", "Element with [attr]@data-parent[/] attribute, but its parent is in the same file."
"s-041", "LoI entry text doesn’t match either the referenced element’s [xhtml]<figcaption>[/] element or its [xhtml]<img>[/] [attr]@alt[/] attribute."
"s-042", "[xhtml]<table>[/] element without [xhtml]<tbody>[/] child."
"s-043", "[val]se:short-story[/] semantic on element that isn’t [xhtml]<article>[/]."
"s-044", "Element with poem or verse semantic, without descendant [xhtml]<p>[/] (stanza) element."
"s-045", "[xhtml]<abbr>[/] element without semantic inflection."
"s-046", "[xhtml]<p>[/] element containing only [xhtml]<span>[/] and [xhtml]<br>[/] elements, but its parent doesn’t have the [val]z3998:poem[/], [val]z3998:verse[/], [val]z3998:song[/], [val]z3998:hymn[/], or [val]z3998:lyrics[/] semantic. [hint]Hint: Multi-line clauses that aren’t verse don’t require [xhtml]<span>[/]s.[/hint]"
"s-047", "[val]noteref[/] as a direct child of element with poem or verse semantic. [hint]Hint: [val]noteref[/]s should be in their parent [xhtml]<span>[/].[/hint]"
"s-048", "[val]se:name[/] semantic on block element. [hint]Hint: [val]se:name[/] indicates the contents is the name of something.[/hint]"
"s-049", "[xhtml]<header>[/] element whose only child is an [xhtml]<h#>[/] element."
"s-050", "[xhtml]<span>[/] element appears to exist only to apply [attr]@epub:type[/]. [hint]Hint: [attr]@epub:type[/] should go on the parent element instead, without a [xhtml]<span>[/] element.[/hint]"
"s-051", "Illegal [val]unk[/] value for language. [hint]Hint: Did you mean [val]und[/] (undefined)?[/hint]"
"s-052", "[xhtml]<abbr>[/] element with illegal [attr]@title[/] attribute."
"s-053", "Colophon line not preceded by [xhtml]<br/>[/]."
"s-054", "[xhtml]<cite>[/] as child of [xhtml]<p>[/] in [xhtml]<blockquote>[/]. [hint]Hint: [xhtml]<cite>[/] should be the direct child of [xhtml]<blockquote>[/].[/hint]"
"s-055", "[xhtml]<th>[/] element not in [xhtml]<thead>[/] ancestor. [hint]Hint: [xhtml]<th>[/] elements used as mid-table headings or horizontal row headings require the [attr]@scope[/] attribute.[/hint]"
"s-056", "Last [xhtml]<p>[/] child of endnote missing backlink."
"s-057", "Backlink noteref fragment identifier doesn’t match endnote number."
"s-058", "Illegal [attr]@z3998:stage-direction[/] semantic. [hint]Hint: [attr]@z3998:stage-direction[/] is only allowed on [xhtml]<i>[/], [xhtml]<abbr>[/], and [xhtml]<p>[/] elements.[/hint]"
"s-059", "Internal link beginning with [val]../text/[/]."
"s-060", "Italics on name that requires quotes instead."
"s-061", "Title and following header content not in a [xhtml]<header>[/] element."
"s-062", "[xhtml]<dt>[/] element in a glossary without exactly one [xhtml]<dfn>[/] child."
"s-063", "[val]z3998:persona[/] semantic on element that isn’t a [xhtml]<b>[/] or [xhtml]<td>[/]."
"s-064", "Endnote citation not wrapped in [xhtml]<cite>[/]. [hint]Hint: Em dashes go within [xhtml]<cite>[/] and it are preceded by exactly one space.[/hint]"
"s-065", "[val]fulltitle[/] semantic on element that isn’t in the half title."
"s-066", "Header element missing [val]se:label[/] semantic."
"s-067", "Header element with a [val]se:label[/] semantic child, but without an [val]z3998:ordinal[/] semantic child."
"s-068", "Header element missing [val]z3998:ordinal[/] semantic."
"s-069", "[xhtml]<body>[/] element missing direct child [xhtml]<section>[/] or [xhtml]<article>[/] element."
"s-070", "[xhtml]<h#>[/] element without semantic inflection."
"s-071", "Sectioning element with more than one heading element."
"s-072", "Element with single [xhtml]<span>[/] child. [hint]Hint: Remove the [xhtml]<span>[/] and promote its attributes to its parent element.[/hint]"
"s-073", "Header element that requires [val]se:label[/] and [val]z3998:ordinal[/] semantic children."
"s-074", "[xhtml]<th>[/] element with no text content should be a [xhtml]<td>[/] element instead."
"s-075", "[xhtml]<body>[/] element with direct children that aren’t [xhtml]<section>[/], [xhtml]<article>[/], or [xhtml]<nav>[/]."
"s-076", "Dedication with letter semantics. [hint]Hint: Dedications are never letters, even if they appear to be addressed to someone.[/hint]"
"s-077", "[xhtml]<header>[/] element preceded by non-sectioning element."
"s-078", "[xhtml]<footer>[/] element followed by non-sectioning element."
"s-079", "Element containing only white space."
"s-080", "[xhtml]<td>[/] in drama containing both inline text and a block-level element. [hint]Hint: All children of [xhtml]<td>[/] should either be only text, or only block-level elements.[/hint]"
"s-081", "[xhtml]<p>[/] preceded by [xhtml]<figure>[/], [xhtml]<blockquote>[/xhtml], or [xhtml]<table>[/], but without [val]continued[/] class."
"s-082", "Element containing Latin script for a non-Latin-script language, but its [attr]@xml:lang[/] attribute value is missing the [val]-Latn[/] language tag suffix. [hint]Hint: For example Russian transliterated into Latin script would be [val]ru-Latn[/].[/hint]"
"s-083", "[xhtml]<td epub:type=\"z3998:persona\">[/] element with child [xhtml]<p>[/] element."
"s-084", "Poem has incorrect semantics."
"s-085", "[xhtml]<h#>[/] element found in a [xhtml]<section>[/] or a [xhtml]<article>[/] at an unexpected level. [hint]Hint: Headings not in the half title page start at [xhtml]<h2>[/]. If this work has parts, should this header be [xhtml]<h3>[/] or higher?[/hint]"
"s-086", "[text]Op. Cit.[/] or [text]Loc. Cit.[/] in endnote. [hint]Hint: [text]Op. Cit.[/] and [text]Loc. Cit.[/] mean [text]the previous reference[/], which usually doesn’t make sense in a popup endnote. Such references should be expanded.[/hint]"
"s-087", "Subtitle in metadata, but no subtitle in the half title page."
"s-088", "Subtitle in half title page, but no subtitle in metadata."
"s-089", "MathML missing [attr]@alttext[/] attribute."
"s-090", "Invalid language tag."
"s-091", "[xhtml]<span>[/] not followed by [xhtml]<br/>[/] in poetry."
"s-092", "Anonymous contributor with [val]z3998:*-name[/] semantic."
"s-093", "Nested [xhtml]<abbr>[/] element."
"s-094", "Element has an [attr]@xml:lang[/] attribute that incorrectly contains [val]-latn[/] instead of [val]-Latn[/]."
"s-095", "[xhtml]<p>[/] child of [xhtml]<hgroup>[/] in poetry/verse doesn’t have [css]text-align: center;[/] CSS."
"s-096", "Heading element in half title page missing [val]fulltitle[/] semantic."
"s-097", "[xhtml]<a>[/] element without [attr]@href[/] attribute."
"s-098", "[xhtml]<header>[/] element with only one child."
"s-099", "Century not written with numeric ordinals. [hint]Hint: E.g. [text]3rd century[/], not [text]third century[/].[/hint]"
"s-100", "Anonymous digital contributor value not exactly [text]An Anonymous Volunteer[/]."
"s-101", "Anonymous primary contributor value not exactly [text]Anonymous[/]."
"s-102", "[attr]@lang[/] attribute detected. [hint]Hint: Use [attr]@xml:lang[/] instead.[/hint]"
"s-103", "Probable missing semantics for a roman I numeral."
"s-104", "Header element with incompatible semantics. [hint]Hint: Headers should be either [val]title[/] or [val]z3998:ordinal[/], not both.[/hint]"
"s-105", "Date without parent [xhtml]<time>[/] element."
"s-106", "Proper name in the colophon without parent [xhtml]<a href=\"...\">[/] or [xhtml]<b epub:type=\"z3998:given-name\">[/], or [xhtml]<b>[/] if anonymous."
"s-107", "Anonymous contributors in the colophon must be exactly [xhtml]<b>An Anonymous Volunteer</b>[/] or [xhtml]<b>An Unknown Artist</b>[/] or [xhtml]<b>An Anonymous Sponsor</b>[/]. [hint]Hint: Is there a missing [attr]@epub:type[/] semantic?[/hint]"
"s-108", "[xhtml]<thead>[/] element with non-empty [xhtml]<td>[/] descendant. [hint]Hint: Use [xhtml]<th>[/] instead.[/hint]"
"s-109", "[text]BCE[/] or [text]CE[/] in colophon. [hint]Hint: Use [text]BC[/] or [text]AD[/] instead.[/hint]"

TYPOGRAPHY
"t-001", "Illegal double spacing. [hint]Hint: Sentences should be single-spaced. Spaces might include Unicode hair spaces and no-break spaces.[/hint]"
"t-002", "Comma or period outside of double quote. [hint]Hint: Generally punctuation goes within single and double quotes.[/hint]"
"t-003", "[text]“[/] missing matching [text]”[/]. [hint]Hint: When dialog from the same speaker spans multiple [xhtml]<p>[/] elements, it’s correct grammar to omit closing [text]”[/] until the last [xhtml]<p>[/] of dialog.[/hint]"
"t-004", "[text]‘[/] missing matching [text]’[/]."
"t-005", "Newspaper name not italicized."
"t-006", "Comma after producer name, but there are only two producers."
"t-007", "Possessive [text]’s[/] within name italics. [hint]Hint: If the name in italics is doing the possessing, [text]’s[/] goes outside italics.[/hint]"
"t-008", "Repeated punctuation."
"t-009", "Missing no-break space before time and [text]a.m.[/] or [text]p.m.[/]."
"t-010", "Time set with [text].[/] instead of [text]:[/]."
"t-011", "Missing punctuation before closing quotes."
"t-012", "Illegal white space before noteref."
"t-013", "Roman numeral followed by a period. [hint]Hint: When in mid-sentence Roman numerals must not be followed by a period.[/hint]"
"t-014", "Two or more em dashes in a row found. [hint]Hint: Elided words should use the two- or three-em-dash Unicode character, and dialog ending in em dashes should only end in a single em dash.[/hint]"
"t-015", "Numbers not grouped by commas. [hint]Hint: Separate numbers greater than 1,000 with commas at every three numerals.[/hint]"
"t-016", "Initials in [xhtml]<abbr epub:type=\"z3998:*-name\">[/] not separated by spaces."
"t-017", "Ending punctuation inside formatting like bold, small caps, or italics. [hint]Hint: Ending punctuation is only allowed within formatting if the phrase is an independent clause.[/hint]"
"t-018", "Stage direction ending in period next to other punctuation. [hint]Hint: Remove trailing periods in stage direction.[/hint]"
"t-019", "Punctuation outside italics. [hint]Hint: When a complete clause is italicized, ending punctuation except commas must be within containing italics.[/hint]"
"t-020", "Endnote link inside punctuation. [hint]Hint: Endnote links must be outside of punctuation, including quotation marks.[/hint]"
"t-021", "Measurement not to standard. [hint]Hint: Numbers are followed by a no-break space and abbreviated units require an [xhtml]<abbr>[/] element. See [path][link=https://standardebooks.org/manual/1.0.0/8-typography#8.8.5]semos://1.0.0/8.8.5[/][/].[/hint]"
"t-022", "No-break space in [xhtml]<abbr epub:type=\"z3998:*-name\">[/]."
"t-023", "Comma inside [xhtml]<i>[/] element before closing dialog."
"t-024", "Italics outside quotation marks. [hint]Hint: When italicizing language in dialog, italics go inside quotation marks.[/hint]"
"t-025", "Non-typogrified [text]'[/], [text]\"[/] (as [xhtml]&quot;[/]), or [text]--[/] in image [attr]@alt[/] attribute."
"t-026", "[attr]@alt[/] attribute doesn’t end with punctuation. [hint]Hint: [attr]@alt[/] attributes must be composed of complete sentences ending in appropriate punctuation.[/hint]"
"t-027", "Endnote backlink not preceded by exactly one space."
"t-028", "Possible mis-curled quotation mark."
"t-029", "Period followed by lowercase letter. [hint]Hint: Abbreviations require an [xhtml]<abbr>[/] element.[/hint]"
"t-030", "Initialism with spaces or without periods."
"t-031", "[text]A B C[/] must be set as [text]A.B.C.[/] [hint]Hint: [text]A.B.C.[/] isn’t an abbreviation unless used in the sense of [text]A.B.C. store[/].[/hint]"
"t-032", "Initialism or name followed by period. [hint]Hint: Periods go within [xhtml]<abbr>[/]. [xhtml]<abbr>[/]s containing periods that end a clause require the [class]eoc[/] class.[/hint]"
"t-033", "Space after dash."
"t-034", "[xhtml]<cite>[/] element preceded by em dash. [hint]Hint: em dashes go within [xhtml]<cite>[/] elements.[/hint]"
"t-035", "[xhtml]<cite>[/] element not preceded by space."
"t-036", "Em dash used to obscure single digit in year. [hint]Hint: Use a hyphen instead.[/hint]"
"t-037", "[text]”[/] preceded by space."
"t-038", "[text]“[/] before closing [xhtml]</p>[/]."
"t-039", "Initialism followed by [text]’s[/]. [hint]Hint: Plurals of initialisms aren’t followed by [text]’[/].[/hint]"
"t-040", "Subtitle with illegal ending period."
"t-041", "Illegal space before punctuation."
"t-042", "[text]‘[/] used for Greek dasia or [text]’[/] used for Greek psili. [hint]Hint: Use a single precomposed Unicode character, or a combining mark if a precomposed character doesn’t exist.[/hint]"
"t-043", "Non-English loan word set in italics, when modern typography omits italics. [hint]Hint: A word may be correctly italicized when emphasis is desired, if the word is meant to be pronounced with an accent, or if the word is part of non-English speech.[/hint]"
"t-044", "Leading [text]Or[/] in subtitle missing trailing comma."
"t-045", "Element has [val]z3998:persona[/] semantic and is also set in italics."
"t-046", "[text]῾[/] (U+1FFE) detected. [hint]Hint: Use [text]ʽ[/] (U+02BD) instead.[/hint]"
"t-047", "[text]US[/] set without periods. [hint]Hint: Use [text]U.S.[/][/hint]"
"t-048", "Chapter opening text in all caps."
"t-049", "Two-em-dash used for eliding an entire word. [hint]Hint: Use a three-em-dash.[/hint]"
"t-050", "Possessive [text]’s[/] or [text]’[/] outside of element with [val]z3998:persona[/] semantic."
"t-051", "Dialog in [xhtml]<p>[/] that continues to the next [xhtml]<p>[/], but the next [xhtml]<p>[/] doesn’t begin with [text]“[/]."
"t-052", "Stage direction without ending punctuation. [hint]Hint: Ending punctuation is optional in stage direction that is an interjection in a parent clause, and such interjections should begin with a lowercase letter.[/hint]"
"t-053", "Stage direction starting in lowercase letter."
"t-054", "Epigraphs is entirely non-English, but is set in Roman. [hint]Hint: Set it in italics.[/hint]"
"t-055", "Lone acute accent ([val]´[/]). [hint]Hint: Use a more accurate Unicode character like prime for coordinates or measurements, or combining accent or breathing mark for Greek text.[/hint]"
"t-056", "Masculine ordinal indicator ([val]º[/]) used instead of degree symbol ([val]°[/]). [hint]Hint: The masculine ordinal indicator may be appropriate for ordinal numbers read as Latin, i.e. [val]12º[/] reading [val]duodecimo[/].[/hint]"
"t-057", "[xhtml]<p>[/] starting with lowercase letter. [hint]Hint: [xhtml]<p>[/] that continues text after a [xhtml]<blockquote>[/] requires the [class]continued[/] class; and use [xhtml]<br/>[/] to split one clause over many lines.[/hint]"
"t-058", "Illegal character."
"t-059", "Period at the end of [xhtml]<cite>[/] element before endnote backlink."
"t-060", "Old style Bible citation."
"t-061", "Summary-style bridgehead without ending punctuation."
"t-062", "Uppercased [text]a.m.[/] and [text]p.m.[/]"
"t-063", "Non-English confusable phrase set without italics."
"t-064", "Title not correctly titlecased. [hint]Hint: Non-English titles should have an [attr]@xml:lang[/] attribute as they have different titlecasing rules.[/hint]"
"t-065", "Header ending in a period."
"t-066", "Regnal ordinal preceded by [text]the[/]."
"t-067", "Plural [val]z3998:grapheme[/], [val]z3998:phoneme[/], or [val]z3998:morpheme[/] formed without apostrophe ([text]’[/])."
"t-068", "Citation not offset with em dash."
"t-069", "[xhtml]<cite>[/] in epigraph starting with an em dash."
"t-070", "[xhtml]<cite>[/] in epigraph ending in a period."
"t-071", "Multiple transcriptions listed, but preceding text is [text]a transcription[/]."
"t-072", "[text]various sources[/] link not preceded by [text]from[/]."
"t-073", "Possible transcription error in Greek."
"t-074", "Extended sound using hyphen-minus [text]-[/] instead of non-breaking hyphen [text]‑[/]."
"t-075", "Word in verse with acute accent for scansion instead of grave accent."
"t-076", "Grapheme or phoneme not italicized. [hint]Hint: Dialect with missing letters should mark missing letters with [text]’[/].[/hint]"
"t-077", "Punctuation followed by opening quotation."
"t-078", "Illegal hyphenated two-word phrasal adjective that begins with an adverb ending in [text]ly[/]."
"t-079", "Newspaper or magazine name starting with [text]The[/]. [hint]Place [text]The[/] outside of italics and lowercase if appropriate.[/]"

XHTML
"x-001", "[text]utf-8[/] string incorrectly cased. [hint]Hint: [text]utf-8[/] must always be lowercase.[/hint]"
"x-002", "Uppercase in attribute value. [hint]Hint: Attribute values must be all lowercase.[/hint]"
"x-003", "Illegal [attr]@transform[/] attribute. [hint]Hint: SVGs should be optimized to remove use of [attr]@transform[/]. Try using Inkscape to save as an “optimized SVG”.[/hint]"
"x-004", "Illegal [xml]style=\"fill: #000\"[/] or [xml]fill=\"#000\"[/]."
"x-005", "Illegal [attr]@height[/] or [attr]@width[/] attribute on root [xml]<svg>[/] element. [hint]Hint: Size SVGs using the [attr]@viewBox[/] attribute only.[/hint]"
"x-006", "SVG root without [attr]@viewBox[/] attribute. [hint]Hint: [attr]@viewBox[/] must be correctly capitalized.[/hint]"
"x-007", "Illegal [attr]@id[/] attribute starting with a number."
"x-008", "Illegal stray ending [text]>[/]."
"x-009", "Illegal leading 0 in [attr]@id[/] attribute."
"x-010", "Illegal element in [xhtml]<title>[/] element."
"x-011", "Illegal underscore in attribute. [hint]Hint: Use dashes instead of underscores.[/hint]"
"x-012", "Illegal [attr]@style[/] attribute. [hint]Hint: Don’t use inline styles; any element can be targeted with a thoughtful selector.[/hint]"
"x-013", "CSS class found in XHTML, but not any CSS file."
"x-014", "Illegal [attr]@id[/] attribute."
"x-015", "Illegal element in [xhtml]<head>[/]. Only [xhtml]<title>[/] and [xhtml]<link rel=\"stylesheet\">[/] are allowed."
"x-016", "[attr]@xml:lang[/] attribute with value starting in uppercase letter."
"x-017", "[attr]@id[/] attribute value used more than once in ebook."
"x-018", "Unused [attr]@id[/] attribute."
"x-019", "Unexpected value of [attr]@id[/] attribute."
"x-020", "Link to [path]se.css[/] in [xhtml]<head>[/], but this file isn’t an S.E. boilerplate file."
"x-021", "[xhtml]<figure>[/] element with no [attr]@id[/] attribute."
"x-022", "Illegal fractions in SVG [attr]@viewBox[/] attribute."
"x-023", "Invalid CFI."
"x-024", "Illegal character in [attr]@id[/] attribute."
"x-025", "URL includes unescaped characters. [hint]Hint: Characters not in the unreserved character set must be percent escaped.[/]"

TYPOS
"y-001", "Possible typo: Doubled [text]a/the/and/of/or/as/if[/]."
"y-002", "Possible typo: Punctuation followed directly by a letter, without a space."
"y-003", "Possible typo: Paragraph missing ending punctuation."
"y-004", "Possible typo: Mis-curled quotation mark after dash."
"y-005", "Possible typo: Punctuation followed by period or comma."
"y-006", "Possible typo: [text]‘[/] without matching [text]’[/]. [hint]Hint: [text]’[/] are used for elisions; commas and periods must go inside quotation marks.[/hint]"
"y-007", "Possible typo: [text]‘[/] not within [text]“[/]. [hint]Hint: Should [text]‘[/] be replaced with [text]“[/]? Is there a missing closing quote? Is this a nested quote that should be preceded by [text]“[/]? Are quotes in close proximity correctly closed?[/hint]"
"y-008", "Possible typo: Dialog interrupted by interjection but with incorrect closing quote."
"y-009", "Possible typo: Dialog begins with lowercase letter."
"y-010", "Possible typo: Comma ending dialogue."
"y-011", "Possible typo: Two or more [text]’[/] in a row."
"y-012", "Possible typo: [text]”[/] directly followed by letter."
"y-013", "Possible typo: Punctuation not within [text]’[/]."
"y-014", "Possible typo: Unexpected [text].[/] at the end of quotation. [hint]Hint: If a dialog tag follows, should this be [text],[/]?[/hint]"
"y-015", "Possible typo: Misspelled word."
"y-016", "Possible typo: Consecutive periods ([text]..[/])."
"y-017", "Possible typo: [text]“[/] followed by space."
"y-018", "Possible typo: [text]‘[/] followed by space."
"y-019", "Possible typo: [text]”[/] without opening [text]“[/]."
"y-020", "Possible typo: Consecutive comma-period ([text],.[/])."
"y-021", "Possible typo: Closing [text]’[/] without opening [text]‘[/]."
"y-022", "Possible typo: Consecutive quotations without intervening text, e.g. [text]“…” “…”[/]."
"y-023", "Possible typo: Quotation mark within words."
"y-024", "Possible typo: Dash before [text]the/there/is/and/or/they/when[/] probably should be em dash."
"y-025", "Possible typo: Letter/comma/quote mark/letter with no intervening space."
"y-026", "Possible typo: No punctuation before conjunction [text]But/And/For/Nor/Yet/Or[/]."
"y-027", "Possible typo: Extra [text]’[/] at end of paragraph."
"y-028", "Possible typo: [xhtml]<abbr>[/] directly preceded or followed by letter."
"y-029", "Possible typo: Italics followed by a letter."
"y-030", "Possible typo: Lowercase quotation following a period. [hint]Hint: Check either that the period should be a comma, or that the quotation should start with a capital.[/hint]"
"y-031", "Possible typo: Dialog tag missing punctuation."
"y-032", "Possible typo: Italics running into preceding or following characters."
"y-033", "Possible typo: Three-em-dash obscuring an entire word, but not preceded by a space."
"y-034", "Possible typo: [text].[/] embedded in word. [hint]Hint: Abbreviations must be in an [xhtml]<abbr>[/] element.[/hint]"
"y-035", "Possible typo: Single letter. [hint]Hints: Does this need [val]z3998:grapheme[/] or [val]z3998:phoneme[/] or [attr]@xml:lang[/] semantics? Is this dialect requiring [text]’[/] to signify an elided letter?[/hint]"
"y-036", "Possible typo: [text]’[/] after punctuation, but no [text]‘[/]. [hint]Hints: Is [text]‘[/] missing or mis-curled? [text]’[/] that elides a word is placed before punctuation.[/hint]"
"y-037", "Possible typo: Dialog without ending comma."
"y-038", "Possible typo: Dash after punctuation."
"""

NEWLINE_PATTERN = regex.compile(r"\n")

@dataclass
class IgnoreItem:
	"""
	A data class to store ignore values
	"""

	ignore_element: EasyXmlElement
	used: bool
	line: int|None = None

class SourceFile:
	"""
	A source file that can perform regex searches of input text that provides line
	number references to matches.
	"""

	def __init__(self, filename: Path, contents: str, bounds: list[tuple[int, int]] | None = None):
		self.filename = filename
		self.contents = contents
		self._lines = self._ensure_line_bounds(bounds)
		# For binary searching line number lookups on regex matches.
		self._offsets = [offset for (offset, _) in self._lines]

	def sub(self, pattern: str | regex.Pattern[str], replacement: str = "") -> 'SourceFile':
		"""
		Creates a modified view of the source text that retains line number mappings
		to the original text.
		"""
		if isinstance(pattern, str):
			pattern = regex.compile(pattern)

		contents, bounds = self._sub_with_line_mapping(pattern, replacement, self._lines)
		return SourceFile(self.filename, contents, bounds)

	def search(self, pattern: str | regex.Pattern[str]) -> tuple[str, int] | None:
		"""
		Search the file contents to find the first regex match, with line number.
		"""
		if isinstance(pattern, str):
			pattern = regex.compile(pattern)

		match = pattern.search(self.contents)
		if match:
			return (match.group(), self.line_num(match))

		return None

	def findall(self, pattern: str | regex.Pattern[str], flags: int = 0) -> list[tuple[str, int]]:
		"""
		Find all regex matches in the file contents, including line numbers.
		"""

		if isinstance(pattern, str):
			pattern = regex.compile(pattern, flags)

		matches: list[tuple[str, int]] = []
		for match in regex.finditer(pattern, self.contents):
			matches.append((match.group(), self.line_num(match)))

		return matches

	def find_selector(self, selector: str) -> list[tuple[str, int]]:
		"""
		If this file is a CSS file, try to find a CSS selector. If the selector can't be found, return it anyway with line number 0. The file must be pretty-printed using `se clean` for this to work well.
		"""

		# Try to find the selector using a regex.
		matches = self.findall(fr"(?<=^[ \t]*){regex.escape(selector)}(?=(::?[a-z]+)?\s*[,{{])", regex.MULTILINE)

		# In case the regex didn't match anything, include the selector anyway at line 0 which will just show an arrow in the output.
		return matches or [(selector, 0)]

	def line_num(self, match: regex.Match[str]) -> int:
		"""
		Get the original line number based on a regex match of contents.
		"""
		idx = bisect_right(self._offsets, match.start()) - 1
		return 0 if idx < 0 else self._lines[idx][1]

	def _sub_with_line_mapping(self, pattern: regex.Pattern[str], replacement: str = "", bounds: list[tuple[int, int]] | None = None) -> tuple[str, list[tuple[int, int]]]:
		"""
		Processes the contents string, replacing matched patterns while building an
		index mapping of byte offsets in the modified output to line numbers of the
		original input string.
		"""
		bounds = self._ensure_line_bounds(bounds)

		prev_idx = 0
		removed_chars = 0
		for match in pattern.finditer(self.contents):
			# Updating offsets between the prior comment and current match.
			while prev_idx < len(bounds) and bounds[prev_idx][0] <= match.start():
				entry = bounds[prev_idx]
				bounds[prev_idx] = (entry[0] - removed_chars, entry[1])
				prev_idx += 1

			removed_chars += (match.end() - match.start()) - len(replacement)

			# Delete entries for matches that span multiple lines.
			while prev_idx < len(bounds) and bounds[prev_idx][0] < match.end():
				del bounds[prev_idx]

		# Update offsets for lines after the final comment as-needed.
		if removed_chars > 0:
			while prev_idx < len(bounds):
				entry = bounds[prev_idx]
				bounds[prev_idx] = (entry[0] - removed_chars, entry[1])
				prev_idx += 1

		return (pattern.sub(replacement, self.contents), bounds)

	def _ensure_line_bounds(self, bounds: list[tuple[int, int]] | None = None) -> list[tuple[int, int]]:
		if bounds:
			return list(bounds)

		return [(0,1)] + [
			(match.start() + 1, line)
			for (line, match) in enumerate(NEWLINE_PATTERN.finditer(self.contents), 2)
		]

class LintSubmessage:
	"""
	An object representing a single instance of a lint error within a file.

	Contains the original submessage text and can be extended with additional properties like line numbers.
	"""

	def __init__(self, text: str, line_num: int | None = None, column_num: int | None = None):
		self.text = text
		self.line_num = line_num
		self.column_num = column_num

	def __str__(self) -> str:
		return self.text

	@classmethod
	def from_matches(cls, matches: list[tuple[str, int]], formatting_tag: str | None = None) -> list['LintSubmessage']:
		"""Create a list of `LintSubmessage` objects from search match tuples."""
		return [cls(f"[{formatting_tag}]{escape(match_text)}[/]" if formatting_tag else match_text, line_num) for match_text, line_num in sorted(matches, key=lambda x: x[1])]

	@classmethod
	def from_nodes(cls, nodes: list[EasyXmlElement]|list[str]) -> list['LintSubmessage']:
		"""Create a list of `LintSubmessage` objects from xpath nodes. Nodes can either be element or text nodes."""
		submessages: list[LintSubmessage] = []

		for node in nodes:
			if isinstance(node, EasyXmlElement):
				submessages.append(cls(node.to_string(), node.sourceline))
			elif hasattr(node, 'getparent'):
				try:
					submessages.append(cls(node, node.getparent().sourceline)) # type: ignore # `etree` returns a special `str` with the `getparent()` method.
				except AttributeError:
					submessages.append(cls(node, 0))
			else:
				submessages.append(cls(node, 0))

		return sorted(submessages, key=lambda x: x.line_num or 0)

	@classmethod
	def from_node_tags(cls, nodes: list[EasyXmlElement]) -> list['LintSubmessage']:
		"""Create a list of `LintSubmessage` objects from xpath node tag matches."""
		return [cls(node.to_tag_string(), node.sourceline) for node in sorted(nodes, key=lambda node: node.sourceline or 0)]

	@classmethod
	def from_node_text(cls, nodes: list[EasyXmlElement]) -> list['LintSubmessage']:
		"""Create a list of `LintSubmessage` objects from xpath node text values."""
		return [cls(node.inner_text(), node.sourceline) for node in sorted(nodes, key=lambda x: x.sourceline or 0)]

class LintMessage:
	"""
	An object representing an output message for the lint function.

	Contains information like message text, severity, and the epub filename that generated the message.
	"""

	def __init__(self, code: str, text: str, message_type:int=se.MESSAGE_TYPE_WARNING, filename: Path | None = None, submessages: list[str] | set[str] | list[LintSubmessage] | None = None):
		self.code = code
		self.text = text.strip()
		self.filename = filename
		self.message_type = message_type
		self.submessages: list[LintSubmessage] | None = None

		if submessages:
			self.submessages = []
			smallest_indent = 1000
			for submessage in submessages:
				if not isinstance(submessage, LintSubmessage):
					line_num = None
					if hasattr(submessage, 'getparent'):
						line_num = submessage.getparent().sourceline # type: ignore # `etree` returns a special `str` with the `getparent()` method.
					submessage = LintSubmessage(submessage, cast(int|None, line_num)) # We have to `cast()` here because of the special `getparent()` method.
				self.submessages.append(submessage)

				# Try to flatten leading indentation.
				for indent in regex.findall(r"^\t+(?=<)", submessage.text, flags=regex.MULTILINE):
					smallest_indent = min(smallest_indent, len(indent))

			if smallest_indent == 1000:
				smallest_indent = 0

			for submessage in self.submessages:
				if smallest_indent:
					submessage.text = regex.sub(fr"^\t{{{smallest_indent}}}", "", submessage.text, flags=regex.MULTILINE)

class EbookSection:
	"""
	A convenience class representing a section, its expected <h#> level, and its children EbookSections.
	"""

	def __init__(self, section_id: str, depth: int, has_header: bool):
		self.section_id = section_id
		self.children: list[EbookSection] = []
		self.has_header = has_header
		# `<h#>` can't go past 6, but we may go deeper in real life like in _Wealth of Nations_ by Adam Smith.
		self.depth = depth if depth <= 6 else 6

def _build_section_tree(self: 'SeEpub') -> list[EbookSection]:
	"""
	Helper function used in `self.lint()`.

	Walk the files in spine order to build a tree of sections and heading levels.

	INPUTS
	self

	OUTPUTS
	section_tree, A list of `EbookSection`.
	"""

	# `section_tree` is a list of EbookSections.
	# For example, _The Woman in White_ by Wilkie Collins would have a `section_tree` that looks like this:
	# titlepage (1)
	#  imprint (2)
	#  dedication (2)
	#  preface (2)
	#  halftitlepage (2)
	#  part-1 (2)
	#	 division-1-1 (3)
	#	   chapter-1-1-1 (4)
	#	   chapter-1-1-2 (4)
	#	   chapter-1-1-3 (4)
	#	   chapter-1-1-4 (4)
	section_tree: list[EbookSection] = []

	for filename in self.spine_file_paths:
		if not filename.is_file():
			continue

		dom = self.get_dom(filename)
		for dom_section in dom.xpath("/html/body//*[re:test(name(), '^(section|article|nav)$')][@id]"):
			# Start at `<h2>` by default except for the titlepage, which is always `<h1>`.
			starting_depth = 1 if regex.search(r"\btitlepage\b", dom_section.get_attr("epub:type")) else 2

			section = _find_ebook_section(dom_section.get_attr("id"), section_tree)

			section_parent_id = dom_section.get_attr("data-parent", True)

			has_header = bool(dom_section.xpath("./*[re:test(name(), '^h[1-6]$')]"))
			if not has_header:
				has_header = bool(dom_section.xpath(".//*[not(re:test(name(), '^(section|article|nav)$'))]//*[re:test(name(), '^h[1-6]$')]"))

			if not section_parent_id:
				# We don't have a `data-parent`, but do we have a direct parent section in the same file as this section?
				direct_parent = dom_section.xpath("./ancestor::*[re:test(name(), '^(section|article|nav)$')][@id][1]")

				if direct_parent:
					section_parent_id = direct_parent[0].get_attr("id")

			# If we don't have the section in our list yet, and it has a parent, append it to the parent.
			if not section and section_parent_id:
				parent = _find_ebook_section(section_parent_id, section_tree)
				if parent:
					# Only increment the depth if the parent has a header. If it doesn't then we don't want to increment, because we will end up skipping an `<h#>` level (like `<h2>` -> `<h4>` instead of `<h2>` -> `<h3>`).
					parent.children.append(EbookSection(dom_section.get_attr("id"), parent.depth + 1 if parent.has_header else parent.depth, has_header))

			# If we don't have it in our list yet, and it has no parent, append it to the top.
			elif not section:
				section_tree.append(EbookSection(dom_section.get_attr("id"), starting_depth, has_header))

	return section_tree

def _find_ebook_section(section_id: str, sections: list[EbookSection]) -> EbookSection | None:
	"""
	Find an ebook section in a tree of sections.

	INPUTS
	section_id: The name of the section to be found.
	sections: A list of `EbookSection`s.

	OUTPUTS
	The entry from sections, if any, that contains `section_id`.
 	"""

	for section in sections:
		if section.section_id == section_id:
			return section

		target_section = _find_ebook_section(section_id, section.children)

		if target_section:
			return target_section

	return None

def _lint_metadata_checks(self: 'SeEpub') -> list[LintMessage]:
	"""
	Process main metadata checks.

	INPUTS
	self

	OUTPUTS
	A list of `LintMessage` objects.
	"""

	messages: list[LintMessage] = []
	missing_metadata_elements: list[str] = []
	long_description_node = None

	# Check `<dc:description>` for some errors.
	try:
		long_description_node = self.metadata_dom.xpath("/package/metadata/dc:description")[0]
		long_description = unescape(long_description_node.inner_xml())

		metadata_dom_with_parsed_long_description = deepcopy(self.metadata_dom)
		for node in metadata_dom_with_parsed_long_description.xpath("/package/metadata/dc:description"):
			# If the HTML is malformed, this will emit `se.InvalidXmlException` which we catch below.
			new_element = EasyXmlElement(f"<?xml version=\"1.0\" encoding=\"utf-8\"?><root xmlns:dc=\"http://purl.org/dc/elements/1.1/\">{node.to_tag_string()}{long_description}</dc:description></root>")
			node.replace_with(new_element.children[0])

		# Recreate the DOM from the text source, so that line numbers for errors in `<dc:description>` are correct.
		metadata_dom_with_parsed_long_description = EasyXmlTree(metadata_dom_with_parsed_long_description.to_string())

		# Make sure the contents of `<dc:description>` are an escaped XHTML fragment.
		if not regex.search(r"^\s*<p>", long_description) and not regex.match(r"^[A-Z_]+$", long_description.strip()):
			messages.append(LintMessage("m-016", "[xml]<dc:description>[/] must contain an escaped XHTML fragment beginning with [xhtml]<p>[/].", se.MESSAGE_TYPE_ERROR, self.metadata_file_path, LintSubmessage.from_node_tags([long_description_node])))

		# Check that `<dc:description>` doesn't contain any exotic elements.
		nodes = metadata_dom_with_parsed_long_description.xpath("/package/metadata/dc:description//*[not(self::p or self::b or self::i or self::em or self::strong or self::u or self::s or self::a) or @*[not( (local-name() = 'href' and parent::a) or local-name() = 'lang')]]")
		if nodes:
			messages.append(LintMessage("m-094", "[xml]<dc:description>[/] contains illegal element or attribute. [hint]Hint: Only [xhtml]<p>[/], [xhtml]<i>[/], [xhtml]<em>[/], [xhtml]<b>[/], [xhtml]<strong>[/], [xhtml]<u>[/], [xhtml]<s>[/], [xhtml]<a>[/] with [attr]@href[/], and [attr]@lang[/] are allowed.[/hint]", se.MESSAGE_TYPE_ERROR, self.metadata_file_path, LintSubmessage.from_nodes(nodes)))

		# Check if there are non-typogrified quotes or em dashes in metadata descriptions.
		# Have to use `concat()` for the regex because it's not possible to escape both `'` and `"` in the same string in xpath 1.0. See <https://stackoverflow.com/a/57639969>.
		nodes = metadata_dom_with_parsed_long_description.xpath("/package/metadata/dc:description/*[re:test(., concat('([', \"'\", '\"]|\\-\\-|\\s-\\s)'))]")
		if nodes:
			messages.append(LintMessage("m-014", "Non-typogrified character in [xml]<dc:description>[/] element.", se.MESSAGE_TYPE_ERROR, self.metadata_file_path, LintSubmessage.from_nodes(nodes)))

		# Is the first instance of the author's last name a hyperlink in the metadata?
		authors = self.metadata_dom.xpath("/package/metadata/dc:creator")
		for author in authors:
			try:
				author_sort = self.metadata_dom.xpath(f"/package/metadata/meta[@property='file-as'][@refines='#{author.get_attr("id")}']/text()", str)[0]
			except IndexError:
				continue

			author_last_name = regex.sub(r",.+$", "", author_sort)
			# Typogrify apostrophes so that we correctly match in `<dc:description>`.
			author_last_name = author_last_name.replace("'", "’")

			# We ignore `<i>` elements that contain the author name, because sometimes the author name might be in the book title. See _The Education of Henry Adams_.
			# Use `\\b` in the regex to avoid matching words like `Dickensian`.
			nodes = metadata_dom_with_parsed_long_description.xpath(f"/package/metadata/dc:description/p[.//text()[re:test(., '\\b{regex.escape(author_last_name)}\\b', 'i') and not(./ancestor-or-self::i or ./ancestor-or-self::a) and not((./ancestor-or-self::p/preceding-sibling::p//a|./preceding-sibling::a)[re:test(@href, '^https://standardebooks\\.org/.+') and re:test(., '\\b{regex.escape(author_last_name)}\\b', 'i')])]]")
			if nodes:
				messages.append(LintMessage("m-056", "Author name present in [xml]<dc:description>[/] element, but the first instance of their name isn’t linked to their S.E. author page.", se.MESSAGE_TYPE_ERROR, self.metadata_file_path, LintSubmessage.from_nodes(nodes)))

		# Did we mention an SE book in the `<dc:description>`, but without italics?
		# Only match if the title appears to contain an uppercase letter. This prevents matches on a non-title link like `<a href="...">short stories</a>`. Xpath 1.0 doesn't support Unicode character classes like `\p{Letter}` so we do an additional filtering step.
		# Also don't match if preceded by `“` as that might refer to a short work that doesn't need italics (like `“The Vampire”`).
		nodes = metadata_dom_with_parsed_long_description.xpath("/package/metadata/dc:description//a[re:test(@href, '^https://standardebooks\\.org/ebooks/[^/]+/[^/]+') and not(parent::i) and not(.//i) and not(preceding-sibling::node()[re:test(., '“$')])]")
		filtered_nodes: list[EasyXmlElement] = []
		for node in nodes:
			if regex.search(r"[\p{Uppercase_Letter}]", node.inner_text()):
				filtered_nodes.append(node)

		if filtered_nodes:
			messages.append(LintMessage("m-064", "S.E. ebook linked in [xml]<dc:description>[/] but not italicized.", se.MESSAGE_TYPE_ERROR, self.metadata_file_path, LintSubmessage.from_nodes(filtered_nodes)))

		nodes = metadata_dom_with_parsed_long_description.xpath("/package/metadata/dc:description//a[not(re:test(@href, '^https?://standardebooks\\.org'))]")
		if nodes:
			messages.append(LintMessage("m-067", "Non-S.E. link in [xml]<dc:description>[/].", se.MESSAGE_TYPE_ERROR, self.metadata_file_path, LintSubmessage.from_nodes(nodes)))

		nodes = metadata_dom_with_parsed_long_description.xpath("/package/metadata/dc:description/p[re:test(., 'Nobel prize\\b') or re:test(., 'Nobel Prize for\\b')]")
		if nodes:
			messages.append(LintMessage("m-078", "Nobel Prize strings must read [text]Nobel Prize in ...[/].", se.MESSAGE_TYPE_ERROR, self.metadata_file_path, LintSubmessage.from_nodes(nodes)))

		# `xml:lang` is correct for the rest of the publication, but should be `lang` in `<dc:description>`.
		nodes = metadata_dom_with_parsed_long_description.xpath("/package/metadata/dc:description//*[@xml:lang]")
		if nodes:
			messages.append(LintMessage("m-057", "Illegal [attr]@xml:lang[/] attribute in [xml]<dc:description>[/] element. [hint]Hint: [attr]@xml:lang[/] should be [attr]@lang[/].[/hint]", se.MESSAGE_TYPE_ERROR, self.metadata_file_path, LintSubmessage.from_nodes(nodes)))

		# `US` -> `U.S.`.
		nodes = metadata_dom_with_parsed_long_description.xpath("/package/metadata/dc:description/*[re:test(., '\\bUS\\b')]")
		if nodes:
			messages.append(LintMessage("t-047", "[text]US[/] set without periods. [hint]Hint: Use [text]U.S.[/][/hint]", se.MESSAGE_TYPE_ERROR, self.metadata_file_path, LintSubmessage.from_nodes(nodes)))

		# Check for apostrophes outside links in `<dc:description>`.
		matches = regex.findall(r"</a>’s", long_description)
		matches += regex.findall(r"s</a>’", long_description)
		if matches:
			messages.append(LintMessage("m-044", "Possessive [text]’[/] or [text]’s[/] outside of [xhtml]<a>[/] element in [xml]<dc:description>[/].", se.MESSAGE_TYPE_ERROR, self.metadata_file_path, [LintSubmessage(m, long_description_node.sourceline) for m in matches]))

		# Check for HTML entities in `<dc:description>`, but allow `&amp;amp`;.
		matches = regex.findall(r"&[a-z0-9]+?;", long_description.replace("&amp;", ""))
		if matches:
			messages.append(LintMessage("m-018", "HTML entities found. [hint]Hint: Use Unicode equivalents instead.[/hint]", se.MESSAGE_TYPE_ERROR, self.metadata_file_path, [LintSubmessage(m, long_description_node.sourceline) for m in matches]))

		nodes = metadata_dom_with_parsed_long_description.xpath("/package/metadata/dc:description/p[re:test(., '\\s[a-z]+ly-[a-z]')]")
		if nodes:
			messages.append(LintMessage("t-078", "Illegal hyphenated two-word phrasal adjective that begins with an adverb ending in [text]ly[/].", se.MESSAGE_TYPE_WARNING, self.metadata_file_path, LintSubmessage.from_nodes(nodes)))

	except se.InvalidXmlException as ex:
		if long_description_node:
			messages.append(LintMessage("m-015", "Contents of [xml]<dc:description>[/] are not valid XHTML.", se.MESSAGE_TYPE_ERROR, self.metadata_file_path, [LintSubmessage(f"{ex}", long_description_node.sourceline)]))

	except Exception:
		if self.is_se_ebook:
			missing_metadata_elements.append("""<dc:description>""")

	missing_metadata_vars: list[LintSubmessage] = []
	for node in self.metadata_dom.xpath("/package/metadata/*[re:test(., '[A-Z_]{2,}') or re:test(@href, '[A-Z_]{2,}')]"):
		for var in SE_VARIABLES:
			if regex.search(fr"\b{var}\b", node.text) or regex.search(fr"\b{var}\b", node.get_attr("href")):
				missing_metadata_vars.append(LintSubmessage(var, node.sourceline))

	if missing_metadata_vars:
		messages.append(LintMessage("m-036", "Variable not replaced with value.", se.MESSAGE_TYPE_ERROR, self.metadata_file_path, missing_metadata_vars))

	# Check if there are non-typogrified quotes or em dashes in the title.
	try:
		title_node = self.metadata_dom.xpath("/package/metadata/dc:title")[0]
		matches = regex.findall(r"(?:['\"]|\-\-|\s-\s)", title_node.text)
		if matches:
			messages.append(LintMessage("m-012", "Non-typogrified character in [xml]<dc:title>[/] element.", se.MESSAGE_TYPE_ERROR, self.metadata_file_path, [LintSubmessage(m, title_node.sourceline) for m in matches]))

		# Do we need an `<dcterms:alternative>` meta element?
		# Match spelled-out numbers with a word joiner, so for example we don't print `eight` if we matched `eighty`.
		matches = regex.findall(r"(?:[0-9]+|\bone\b|\btwo\b|\bthree\b|\bfour\b|\bfive\b|\bsix\b|\bseven\b|\beight\b|\bnine\b|\bten\b|\beleven\b|\btwelve\b|\bthirteen\b|\bfourteen\b|\bfifteen\b|\bsixteen\b|\bseventeen\b|\beighteen\b|\bnineteen\b|\btwenty\b|\bthirty\b|\bforty\b|\bfifty\b|\bsixty\b|\bseventy\b|\beighty|\bninety)", title_node.text, flags=regex.IGNORECASE)
		if matches and not self.metadata_dom.xpath("/package/metadata/meta[@property='dcterms:alternative']"):
			messages.append(LintMessage("m-052", "[xml]<dc:title>[/] element contains numbers, but no [xml]<meta property=\"dcterms:alternative\" refines=\"#title\"> element in metadata.", se.MESSAGE_TYPE_ERROR, self.metadata_file_path, [LintSubmessage(m, title_node.sourceline) for m in matches]))
	except Exception:
		missing_metadata_elements.append("<dc:title>")

	try:
		file_as_node = self.metadata_dom.xpath("/package/metadata/meta[@property='file-as' and @refines='#title']")[0]
		matches = regex.findall(r".(?:['\"]|\-\-|\s-\s).", file_as_node.text)
		if matches:
			messages.append(LintMessage("m-050", "Non-typogrified character in [xml]<meta property=\"file-as\" refines=\"#title\">[/] element.", se.MESSAGE_TYPE_ERROR, self.metadata_file_path, [LintSubmessage(m, file_as_node.sourceline) for m in matches]))
	except Exception:
		missing_metadata_elements.append("<meta property=\"file-as\" refines=\"#title\">")

	try:
		description_node = self.metadata_dom.xpath("/package/metadata/meta[@property=\"schema:abstract\"]")[0]
		matches = regex.findall(r"(?:['\"]|\-\-|\s-\s)", description_node.text)
		if matches:
			messages.append(LintMessage("m-013", "Non-typogrified character in [xml]<meta property=\"schema:abstract\">[/] element.", se.MESSAGE_TYPE_ERROR, self.metadata_file_path, [LintSubmessage(m, description_node.sourceline) for m in matches]))
	except Exception:
		missing_metadata_elements.append("<meta property=\"schema:abstract\">")

	# Check for punctuation outside quotes. We don't check single quotes because contractions are too common.
	# We can't use xpath's built-in regex because it doesn't support Unicode classes.
	matching_nodes: list[EasyXmlElement] = []
	for node in self.metadata_dom.xpath("/package/metadata/*"):
		if node.text and regex.search(r"[\p{Letter}]+”[,\.](?! …)", node.text):
			matching_nodes.append(node)

	if matching_nodes:
		messages.append(LintMessage("t-002", "Comma or period outside of double quote. [hint]Hint: Generally punctuation goes within single and double quotes.[/hint]", se.MESSAGE_TYPE_WARNING, self.metadata_file_path, LintSubmessage.from_nodes(matching_nodes)))

	# Check that the word count is correct, if it's currently set.
	if self.is_se_ebook:
		word_count_elements = self.metadata_dom.xpath("/package/metadata/meta[@property='schema:wordCount']")
		if word_count_elements:
			word_count = word_count_elements[0].text
			if word_count != "WORD_COUNT" and int(word_count) != self.get_word_count():
				messages.append(LintMessage("m-065", "Word count in metadata doesn’t match actual word count.", se.MESSAGE_TYPE_ERROR, self.metadata_file_path))
		else:
			missing_metadata_elements.append("""<meta property="schema:wordCount">""")

	# Check if `production-notes.md` is empty.
	production_notes_path = self.path / "production-notes.md"
	if production_notes_path.exists():
		with open(production_notes_path, "r", encoding="utf-8") as file:
			first_char = se.read_utf8(file)[:1]

			if not first_char:
				messages.append(LintMessage("m-084", "Empty file. [hint]Hint: Empty files should be deleted.[/hint]", se.MESSAGE_TYPE_ERROR, production_notes_path))

	# Check if we have a subtitle but no full title.
	# There is no string replace function in xpath, but luckily `translate()` replaces exactly one character with another.
	nodes = self.metadata_dom.xpath("/package/metadata[not(./meta[@property='title-type' and text()='expanded'])]/dc:title[@id=translate(/package/metadata/meta[@property='title-type' and text()='subtitle']/@refines, '#', '')]")
	if nodes:
		messages.append(LintMessage("m-011", "Subtitle in metadata, but no expanded title element.", se.MESSAGE_TYPE_ERROR, self.metadata_file_path, LintSubmessage.from_nodes(nodes)))

	# Check for tags that imply other tags.
	implied_tags = {"Fiction": ["Science Fiction", "Drama", "Fantasy"]}
	submessages: list[LintSubmessage] = []
	for implied_tag, tags in implied_tags.items():
		if self.metadata_dom.xpath(f"/package/metadata/meta[@property='schema:genre' and text()={se.easy_xml.escape_xpath(implied_tag)}]"):
			for tag in tags:
				implying_nodes = self.metadata_dom.xpath(f"/package/metadata/meta[@property='schema:genre' and text()={se.easy_xml.escape_xpath(tag)}]")
				for node in implying_nodes:
					submessages.append(LintSubmessage(f"{node.text} implies {implied_tag}", node.sourceline))

	if submessages:
		messages.append(LintMessage("m-058", "[val]schema:genre[/] that implies other [val]schema:genre[/]. [hint]Hint: Remove the [val]schema:genre[/] that is implied.[/hint]", se.MESSAGE_TYPE_ERROR, self.metadata_file_path, submessages))

	# Check for `comprised of`.
	nodes = self.metadata_dom.xpath("/package/metadata/*[re:test(., '[Cc]omprised of')]")
	if nodes:
		messages.append(LintMessage("m-069", "[text]comprised of[/] in metadata. [hint]Hint: Is there a better phrase to use here?[/hint]", se.MESSAGE_TYPE_ERROR, self.metadata_file_path, LintSubmessage.from_nodes(nodes)))

	# Check for illegal em dashes in `<dc:subject>`.
	nodes = self.metadata_dom.xpath("/package/metadata/dc:subject[contains(text(), '—')]")
	if nodes:
		messages.append(LintMessage("m-019", "Illegal em dash in [xml]<dc:subject>[/] element. [hint]Hint: Use [text]--[/].[/hint]", se.MESSAGE_TYPE_ERROR, self.metadata_file_path, [LintSubmessage(node.text, node.sourceline) for node in nodes]))

	# Check for whitespace around double hyphens in LCSH subjects.
	nodes = self.metadata_dom.xpath("/package/metadata/dc:subject[re:test(., '\\s--|--\\s') and concat('#', @id) = /package/metadata/meta[@property='authority' and text()='LCSH']/@refines]")
	if nodes:
		messages.append(LintMessage("m-096", "Whitespace around [text]--[/] in LCSH [xml]<dc:subject>[/] element.", se.MESSAGE_TYPE_ERROR, self.metadata_file_path, LintSubmessage.from_nodes(nodes)))

	# Check organization names and their file-as values when a contributor has a matching URL.
	for url_pattern, name in (
		(r"^https://www\.pgdp\.net", "Distributed Proofreaders"),
		(r"^https://www\.pgdp\.org/ols\b", "Distributed Proofreaders Open Library System"),
		(r"^https://www\.pgdpcanada\.net", "Distributed Proofreaders Canada"),
		(r"^https://www\.fadedpage\.com", "Faded Page"),
		(r"^https://en\.wikisource\.org/", "Wikisource"),
	):
		contributor_links = f"/package/metadata/link[re:test(@href, '{url_pattern}')]/@refines"
		nodes = self.metadata_dom.xpath(f"/package/metadata/dc:contributor[concat('#', @id) = {contributor_links} and not(text()='{name}')] | /package/metadata/meta[@property='file-as' and @refines = {contributor_links} and substring(@refines, 2) = /package/metadata/dc:contributor/@id and not(text()='{name}')]")
		if nodes:
			messages.append(LintMessage("m-071", f"Contributor name must be [text]{name}[/].", se.MESSAGE_TYPE_ERROR, self.metadata_file_path, LintSubmessage.from_nodes(nodes)))

	# Check for incorrect `anonymous` strings in metadata.
	nodes = self.metadata_dom.xpath("/package/metadata/dc:contributor[re:test(., 'anonymous', 'i') and text() != 'Anonymous'] | /package/metadata/meta[@property='file-as' and re:test(., 'anonymous', 'i') and text() != 'Anonymous']")
	if nodes:
		messages.append(LintMessage("m-073", "Anonymous contributor values must be exactly [text]Anonymous[/].", se.MESSAGE_TYPE_ERROR, self.metadata_file_path, LintSubmessage.from_nodes(nodes)))

	# Check for illegal family name suffix formatting in contributor names.
	nodes = self.metadata_dom.xpath("/package/metadata/*[self::dc:creator or self::dc:contributor or self::meta[@property='schema:alternateName']][re:test(., ', (Jr\\.|Sr\\.|Junior|Senior|[XIV]+)$| (Junior|Senior)$')]")
	if nodes:
		messages.append(LintMessage("m-102", "Illegal family name suffix formatting. [hint]Hint: Family name suffixes should be listed as [text]NAME ABBREVIATED_SUFFIX[/], e.g. [text]John Doe Jr.[/].[/]", se.MESSAGE_TYPE_ERROR, self.metadata_file_path, LintSubmessage.from_nodes(nodes)))

	# Check for titles at the start of contributor names.
	nodes = self.metadata_dom.xpath(r"/package/metadata/*[self::dc:creator or self::dc:contributor or self::meta[@property='schema:alternateName']][re:test(., '^(Sir|Comte|Graf|Count|Baron|Duke|Baroness)\b')]")
	if nodes:
		messages.append(LintMessage("m-103", "Illegal honorific in contributor name.", se.MESSAGE_TYPE_ERROR, self.metadata_file_path, LintSubmessage.from_nodes(nodes)))

	# Check for metadata elements.
	nodes = self.metadata_dom.xpath("/package/metadata/*[not(name()='link') and not(normalize-space(.)) and not(./*)]")
	if nodes:
		messages.append(LintMessage("m-022", "Empty element in metadata.", se.MESSAGE_TYPE_ERROR, self.metadata_file_path, LintSubmessage.from_nodes(nodes)))

	# Check for illegal VCS URLs.
	expected_vcs_url = self.generate_vcs_url()
	nodes = self.metadata_dom.xpath(f"/package/metadata/link[@rel='schema:codeRepository' and not(@href='{expected_vcs_url}')]")
	if nodes:
		messages.append(LintMessage("m-009", "Unexpected value for [attr]@href[/] attribute in [xml]<link rel=\"schema:codeRepository\">[/] element.", se.MESSAGE_TYPE_ERROR, self.metadata_file_path, [LintSubmessage(f"Found: {node.get_attr("href")}\nExpected: {expected_vcs_url}", node.sourceline) for node in nodes]))

	# Check for illegal `schema:genre` values.
	illegal_subjects: list[EasyXmlElement] = []
	nodes = self.metadata_dom.xpath("/package/metadata/meta[@property='schema:genre']")
	if nodes:
		node_string_values: list[str] = []

		for node in nodes:
			node_inner_text = node.inner_text()
			node_string_values.append(node_inner_text)

			if node_inner_text not in SE_GENRES and node_inner_text != "TAG":
				illegal_subjects.append(node)

		if illegal_subjects:
			messages.append(LintMessage("m-020", "Illegal value for [xml]<meta property=\"schema:genre\">[/] element.", se.MESSAGE_TYPE_ERROR, self.metadata_file_path, LintSubmessage.from_node_text(illegal_subjects)))

		if sorted(node_string_values) != node_string_values:
			messages.append(LintMessage("m-053", "[xml]<meta property=\"schema:genre\">[/] elements not in alphabetical order.", se.MESSAGE_TYPE_ERROR, self.metadata_file_path))

	elif self.is_se_ebook:
		messages.append(LintMessage("m-021", "No [xml]<meta property=\"schema:genre\">[/] element found.", se.MESSAGE_TYPE_ERROR, self.metadata_file_path))

	# Check that each `<dc:title>` has a file-as and title-type, if applicable.
	titles_missing_file_as: list[EasyXmlElement] = []
	titles_missing_title_type: list[EasyXmlElement] = []
	titles = self.metadata_dom.xpath("/package/metadata/dc:title")
	for node in titles:
		if not self.metadata_dom.xpath(f"/package/metadata/meta[@property='file-as' and @refines='#{node.get_attr("id")}']"):
			titles_missing_file_as.append(node)

		# Only check for title-type if there is more than one `<dc:title>`.
		if len(titles) > 1 and not self.metadata_dom.xpath(f"/package/metadata/meta[@property='title-type' and @refines='#{node.get_attr("id")}']"):
			titles_missing_title_type.append(node)

	if titles_missing_file_as:
		messages.append(LintMessage("m-062", "[xml]<dc:title>[/] element missing matching [xml]<meta property=\"file-as\">[/] element.", se.MESSAGE_TYPE_ERROR, self.metadata_file_path, LintSubmessage.from_nodes(titles_missing_file_as)))

	if titles_missing_title_type:
		messages.append(LintMessage("m-068", "[xml]<dc:title>[/] element missing matching [xml]<meta property=\"title-type\">[/] element.", se.MESSAGE_TYPE_ERROR, self.metadata_file_path, LintSubmessage.from_nodes(titles_missing_title_type)))

	# Check for illegal language attributes on alternate-script metadata.
	nodes = self.metadata_dom.xpath("/package/metadata/meta[@property='alternate-script' and @xml:lang]")
	if nodes:
		messages.append(LintMessage("m-097", "Illegal [attr]@xml:lang[/] attribute on [xml]<meta property=\"alternate-script\">[/] element.", se.MESSAGE_TYPE_ERROR, self.metadata_file_path, LintSubmessage.from_nodes(nodes)))

	# Check for `CDATA` elements.
	# Read the raw file contents because converting a DOM tree to string removes `CDATA` elements.
	source_file = SourceFile(self.metadata_file_path, self.get_file(self.metadata_file_path))
	matches = source_file.findall(r"<!\[CDATA\[")
	if matches:
		messages.append(LintMessage("m-017", "Illegal [xml]<!\\[CDATA\\[[/]. [hint]Hint: Run [command]se[/] [subcommand]clean[/] to canonicalize [xml]<!\\[CDATA\\[[/] elements.[/hint]", se.MESSAGE_TYPE_ERROR, self.metadata_file_path, LintSubmessage.from_matches(matches)))

	# Check that our provided identifier matches the generated identifier.
	if self.is_se_ebook:
		try:
			identifier = self.metadata_dom.xpath("/package/metadata/dc:identifier")[0]
			expected_identifier = self.generate_identifier()
			# We make an exception for identifiers ending in `et al` because that indicates the identifier was set manually because there were too many contributors.
			if identifier.text != expected_identifier and not regex.search(r"_et-al$", identifier.text):
				messages.append(LintMessage("m-023", "Unexpected value for [xml]<dc:identifier>[/] element.", se.MESSAGE_TYPE_ERROR, self.metadata_file_path, [LintSubmessage(f"Found: {identifier.text}\nExpected: {expected_identifier}", identifier.sourceline)]))
		except Exception:
			missing_metadata_elements.append("<dc:identifier>")

	# Check that metadata refinements start with a fragment identifier.
	nodes = self.metadata_dom.xpath("/package/metadata/*[self::meta or self::link][@refines and not(starts-with(@refines, '#'))]")
	if nodes:
		messages.append(LintMessage("m-101", "[attr]@refines[/] attribute must start with [val]#[/].", se.MESSAGE_TYPE_ERROR, self.metadata_file_path, LintSubmessage.from_nodes(nodes)))

	# Check if `schema:alternateName` matches their titlepage name.
	duplicate_names: list[LintSubmessage] = []
	invalid_refines: list[LintSubmessage] = []
	nodes = self.metadata_dom.xpath("/package/metadata/meta[@property='schema:alternateName']")
	for node in nodes:
		try:
			refines = node.get_attr("refines").replace("#", "")
			try:
				name = self.metadata_dom.xpath(f"/package/metadata/*[@id={se.easy_xml.escape_xpath(refines)}]")[0].text
				if name == node.text:
					duplicate_names.append(LintSubmessage(name, node.sourceline))
			except Exception:
				invalid_refines.append(LintSubmessage(refines, node.sourceline))
		except Exception:
			invalid_refines.append(LintSubmessage("<meta property=\"schema:alternateName\">", node.sourceline))

	if duplicate_names:
		messages.append(LintMessage("m-024", "[xml]<meta property=\"schema:alternateName\">[/] property identical to regular name. [hint]Hint: If the two are identical, then the full name [xml]<meta>[/] element must be removed.[/hint]", se.MESSAGE_TYPE_ERROR, self.metadata_file_path, duplicate_names))

	if invalid_refines:
		messages.append(LintMessage("m-010", "Invalid [attr]@refines[/] attribute value.", se.MESSAGE_TYPE_ERROR, self.metadata_file_path, invalid_refines))

	nodes = self.metadata_dom.xpath("/package/metadata/meta[re:test(., '^https?://id\\.loc\\.gov/authorities/(names/)?n[^/]+/?$') and not(re:test(., '^https://id\\.loc\\.gov/authorities/names/[^/\\.]+\\.html$'))] | /package/metadata/link[re:test(@href, '^https?://id\\.loc\\.gov/authorities/(names/)?n[^/]+/?$') and not(re:test(@href, '^https://id\\.loc\\.gov/authorities/names/[^/\\.]+\\.html$'))]")
	if nodes:
		messages.append(LintMessage("m-008", "Non-canonical Library of Congress Name Authority URI. Expected: [url]https://id.loc.gov/authorities/names/<IDENTIFIER>.html[/].", se.MESSAGE_TYPE_ERROR, self.metadata_file_path, LintSubmessage.from_nodes(nodes)))

	invalid_description = self.metadata_dom.xpath("/package/metadata/meta[@property=\"schema:abstract\" and not(re:test(., '^[A-Z_]+$')) and re:test(., '[^\\.”]$')]")
	if invalid_description:
		messages.append(LintMessage("m-055", "[xml]<meta property=\"schema:abstract\">[/] element doesn’t end with a period.", se.MESSAGE_TYPE_ERROR, self.metadata_file_path, [LintSubmessage("..." + invalid_description[0].text[-10:], invalid_description[0].sourceline)]))

	# Does the manifest match the generated manifest?
	try:
		manifest = self.metadata_dom.xpath("/package/manifest")[0]
		if manifest.to_string().replace("\t", "") != self.generate_manifest().to_string().replace("\t", ""):
			messages.append(LintMessage("m-042", "[xml]<manifest>[/] element doesn’t match expected structure.", se.MESSAGE_TYPE_ERROR, self.metadata_file_path))
	except Exception:
		missing_metadata_elements.append("<manifest>")

	if missing_metadata_elements:
		messages.append(LintMessage("m-051", "Missing expected element in metadata.", se.MESSAGE_TYPE_ERROR, self.metadata_file_path, missing_metadata_elements))

	# Check for common typos in description.
	for node in self.metadata_dom.xpath("/package/metadata/meta[@property=\"schema:abstract\"]") + self.metadata_dom.xpath("/package/metadata/dc:description"):
		matches = regex.findall(r"(?<!’)\b(and and|the the|if if|of of|or or|as as)\b(?![-’])", node.text, flags=regex.IGNORECASE)
		matches += regex.findall(r"\ba a\b(?!-)", node.text)
		if matches:
			messages.append(LintMessage("y-001", "Possible typo: Doubled [text]a/the/and/of/or/as/if[/].", se.MESSAGE_TYPE_WARNING, self.metadata_file_path, [LintSubmessage(m, node.sourceline) for m in matches]))

	nodes = self.metadata_dom.xpath("/package/metadata//*[re:test(., '[,;][a-z]', 'i')]")
	if nodes:
		messages.append(LintMessage("y-002", "Possible typo: Punctuation followed directly by a letter, without a space.", se.MESSAGE_TYPE_WARNING, self.metadata_file_path, LintSubmessage.from_nodes(nodes)))

	nodes = self.metadata_dom.xpath("/package/metadata/meta[@property='title-type' and text()='main' and not(following-sibling::meta[@property='title-type'])] | /package/metadata/meta[@property='title-type' and (text()='subtitle' or text()='expanded' or text()='short') and not(preceding-sibling::meta[@property='title-type' and text()='main'])]")
	if nodes:
		messages.append(LintMessage("m-083", "[xhtml]<meta property=\"title-type\">[/] element without sibling element with contents of [val]main[/], [val]subtitle[/], [val]expanded[/], or [val]short[/].", se.MESSAGE_TYPE_ERROR, self.metadata_file_path, LintSubmessage.from_nodes(nodes)))

	nodes = self.metadata_dom.xpath("/package/metadata/meta[@property='term' and re:test(., '^https?://')]")
	if nodes:
		messages.append(LintMessage("m-066", "Subject identifiers must be IDs and not URLs.", se.MESSAGE_TYPE_ERROR, self.metadata_file_path, LintSubmessage.from_nodes(nodes)))

	nodes = self.metadata_dom.xpath("/package/metadata/meta[@property='role' and @scheme='marc:relators']")
	marc_relator_groups: dict[str, list[str]] = defaultdict(list)
	non_alphabetized_marc_relator_groups: list[str] = []
	valid_marc_relators: list[str] = ['abr','acp','act','adi','adp','anc','anl','anm','ann','ant','ape','apl','app','aqt','arc','ard','arr','art','asg','asn','ato','att','auc','aud','aue','aup','aus','aut','bdd','bjd','bka','bkd','bkp','blw','bnd','bpd','brd','brl','bsl','cad','cas','ccp','chr','cli','cll','clr','clt','cmm','cmp','cmt','cnd','cng','cns','coe','col','com','con','cop','cor','cos','cot','cou','cov','cpc','cpe','cph','cpl','cpt','cre','crp','crr','crt','csl','csp','cst','ctb','cte','ctg','ctr','cts','ctt','cur','cwt','dbd','dbp','dfd','dfe','dft','dgc','dgg','dgs','dis','djo','dln','dnc','dnr','dpc','dpt','drm','drt','dsr','dst','dtc','dte','dtm','dto','dub','edc','edd','edm','edt','egr','elg','elt','eng','enj','etr','evp','exp','fac','fds','fld','flm','fmd','fmk','fmo','fmp','fnd','fon','fpy','frg','gdv','gis','grt','gst','his','hnr','hst','ill','ilu','ink','ins','inv','isb','itr','ive','ivr','jud','jug','lbr','lbt','ldr','led','lee','lel','len','let','lgd','lie','lil','lit','lsa','lse','lso','ltg','ltr','lyr','mcp','mdc','med','mfp','mfr','mka','mod','mon','mrb','mrk','msd','mte','mtk','mup','mus','mxe','nan','nrt','onp','opn','org','orm','osp','oth','own','pad','pan','pat','pbd','pbl','pdr','pfr','pht','plt','pma','pmn','pnc','pop','ppm','ppt','pra','prc','prd','pre','prf','prg','prm','prn','pro','prp','prs','prt','prv','pta','pte','ptf','pth','ptt','pup','rap','rbr','rcd','rce','rcp','rdd','red','ren','res','rev','rpc','rps','rpt','rpy','rse','rsg','rsp','rsr','rst','rth','rtm','rxa','sad','sce','scl','scr','sde','sds','sec','sfx','sgd','sgn','sht','sll','sng','spk','spn','spy','srv','std','stg','stl','stm','stn','str','swd','tad','tau','tcd','tch','ths','tld','tlg','tlh','tlp','trc','trl','tyd','tyg','uvp','vac','vdg','vfx','wac','wal','wam','wat','waw','wdc','wde','wfs','wft','wfw','win','wit','wpr','wst','wts']
	invalid_marc_relators_nodes: list[EasyXmlElement] = []

	for node in nodes:
		refines = node.get_attr('refines')
		marc_relator_groups[refines].append(node.text)

		# Check for misspelled MARC relators.
		if node.text not in valid_marc_relators:
			invalid_marc_relators_nodes.append(node)

	for group, items in marc_relator_groups.items():
		unsorted_items = items.copy()
		items.sort()
		if not unsorted_items == items:
			non_alphabetized_marc_relator_groups.append(group)

	if non_alphabetized_marc_relator_groups:
		messages.append(LintMessage("m-087", "MARC relators not in alphabetical order.", se.MESSAGE_TYPE_ERROR, self.metadata_file_path, LintSubmessage.from_nodes(non_alphabetized_marc_relator_groups)))

	if invalid_marc_relators_nodes:
		messages.append(LintMessage("m-091", "Possibly misspelled MARC relator found.", se.MESSAGE_TYPE_ERROR, self.metadata_file_path, LintSubmessage.from_node_text(invalid_marc_relators_nodes)))

	# Check that each contributor and creator has at least one MARC role.
	nodes = [node for node in self.metadata_dom.xpath("/package/metadata/dc:contributor | /package/metadata/dc:creator") if f"#{node.get_attr("id")}" not in marc_relator_groups]
	if nodes:
		messages.append(LintMessage("m-098", "[xml]<dc:contributor>[/] or [xml]<dc:creator>[/] element missing a MARC role.", se.MESSAGE_TYPE_ERROR, self.metadata_file_path, LintSubmessage.from_nodes(nodes)))

	# Check that each contributor and creator has a matching file-as refinement.
	nodes = self.metadata_dom.xpath("/package/metadata/*[self::dc:contributor or self::dc:creator][not(concat('#', @id) = /package/metadata/meta[@property='file-as']/@refines)]")
	if nodes:
		messages.append(LintMessage("m-105", "Contributor missing [xml]<meta property=\"file-as\">[/] element.", se.MESSAGE_TYPE_ERROR, self.metadata_file_path, LintSubmessage.from_nodes(nodes)))

	# Check for `<meta refines="...">` in the wrong block.
	nodes = self.metadata_dom.xpath("/package/metadata/meta[@refines][preceding-sibling::*[not(@refines)][1][self::dc:contributor or self::dc:creator]][not(@refines = concat('#', preceding-sibling::*[not(@refines)][1]/@id))]")
	if nodes:
		messages.append(LintMessage("m-106", "[xml]<meta>[/] element refines an ID outside its contributor block.", se.MESSAGE_TYPE_ERROR, self.metadata_file_path, LintSubmessage.from_nodes(nodes)))

	# Only Wikipedia and Library of Congress URLs can use schema:sameAs.
	nodes = self.metadata_dom.xpath("/package/metadata/link[@rel='schema:sameAs' and not(starts-with(@href, 'https://en.wikipedia.org/') or starts-with(@href, 'https://id.loc.gov/'))]")
	if nodes:
		messages.append(LintMessage("m-108", "[val]schema:sameAs[/] URL not pointing to [url]https://en.wikipedia.org/[/] or [url]https://id.loc.gov/[/]. [hint]Hint: Other URLs should be [val]schema:url[/].[/hint]", se.MESSAGE_TYPE_ERROR, self.metadata_file_path, LintSubmessage.from_nodes(nodes)))

	# Check for single contributors that have multiple `schema:sameAs` URLs pointing at the same site.
	nodes = self.metadata_dom.xpath("/package/metadata/link[@rel='schema:sameAs']")
	same_as_entries: dict[str, list[tuple[str, 'EasyXmlElement']]] = {}
	# Group entries by role.
	for node in nodes:
		refines = node.get_attr("refines", False)
		domain = ''
		href = node.get_attr("href", False)
		if href:
			domain = urlsplit(href).netloc

		if refines and domain:
			if not refines in same_as_entries:
				same_as_entries[refines] = []
			same_as_entries[refines].append((domain, node))

	# Check to see if each group has duplicate domains.
	for _, v in same_as_entries.items():
		# Check for multiple authority records or Wikipedia articles for the same contributor.
		nacoaf_nodes: list[EasyXmlElement] = [node for domain, node in v if domain == "id.loc.gov" and urlsplit(node.get_attr("href")).path.startswith("/authorities/names/")]
		if len(nacoaf_nodes) > 1:
			messages.append(LintMessage("m-099", "A single contributor has multiple NACOAF URLs.", se.MESSAGE_TYPE_ERROR, self.metadata_file_path, LintSubmessage.from_nodes(nacoaf_nodes)))

		wikipedia_nodes: list[EasyXmlElement] = [node for domain, node in v if domain == "wikipedia.org" or domain.endswith(".wikipedia.org")]
		if len(wikipedia_nodes) > 1:
			messages.append(LintMessage("m-100", "A single contributor has multiple Wikipedia URLs.", se.MESSAGE_TYPE_ERROR, self.metadata_file_path, LintSubmessage.from_nodes(wikipedia_nodes)))

		domains: list[str] = []
		for entry in v:
			domains.append(entry[0])

		duplicate_domains = {domain for domain in domains if domains.count(domain) > 1}

		invalid_nodes: list['EasyXmlElement'] = []
		for entry in v:
			if entry[0] in duplicate_domains:
				invalid_nodes.append(entry[1])

		if invalid_nodes:
			messages.append(LintMessage("m-093", "A single contributor has multiple [val]schema:sameAs[/] URLs to the same site.", se.MESSAGE_TYPE_ERROR, self.metadata_file_path, LintSubmessage.from_nodes(invalid_nodes)))

	return messages

def _get_malformed_urls(dom: EasyXmlTree, filename: Path) -> list[LintMessage]:
	"""
	Helper function used in self.lint()
	Get a list of URLs in the epub that don't match SE standards.

	INPUTS
	dom: A ODM tree to check
	filename: The filename being processed

	OUTPUTS
	A list of LintMessage objects.
	"""

	messages: list[LintMessage] = []

	# Allow URI delimiters and percent escapes, but reject characters that require escaping in href attributes.
	nodes = dom.xpath(r"""//*[re:test(@href, "[^a-zA-Z0-9._~:/?#\[\]@!$&'()*+,;=%-]")]""")
	if nodes:
		messages.append(LintMessage("x-025", "URL includes unescaped characters. [hint]Hint: Characters not in the unreserved character set must be percent escaped.[/]", se.MESSAGE_TYPE_ERROR, filename, LintSubmessage.from_nodes(nodes)))

	search_regex = r"^https?://[^/]+[^/]$"
	nodes = dom.xpath(f"/package/metadata/*[(re:test(., '{search_regex}') or re:test(@href, '{search_regex}'))] | /html/body//a[re:test(@href, '{search_regex}')]")
	if nodes:
		messages.append(LintMessage("m-003", "Bare URL without trailing slash.", se.MESSAGE_TYPE_ERROR, filename, LintSubmessage.from_nodes(nodes)))

	# Require canonical GitHub URLs in metadata and XHTML links.
	search_regex = r"^([a-zA-Z][a-zA-Z0-9+.-]*:)?//([^/?#]*\.)?github\.com([/:?#]|$)"
	expected_regex = r"^https://github\.com/.*[^/]$"
	nodes = dom.xpath(f"/package/metadata/*[((re:test(., '{search_regex}', 'i') and not(re:test(., '{expected_regex}'))) or (re:test(@href, '{search_regex}', 'i') and not(re:test(@href, '{expected_regex}'))))] | /html/body//a[re:test(@href, '{search_regex}', 'i') and not(re:test(@href, '{expected_regex}'))]")
	if nodes:
		messages.append(LintMessage("m-109", "Non-canonical GitHub URL. [hint]Hint: URLs must start with [url]https://github.com/[/] and have no trailing slash.[/hint]", se.MESSAGE_TYPE_ERROR, filename, LintSubmessage.from_nodes(nodes)))

	search_regex = r"^https?://(.+\.)?fadedpage\.com/"
	expected_regex = r"^https://www\.fadedpage\.com/showbook\.php\?pid=[a-zA-Z0-9]+$"
	nodes = dom.xpath(f"/package/metadata/*[( (re:test(., '{search_regex}') and not(re:test(., '{expected_regex}'))) or (re:test(@href, '{search_regex}') and not(re:test(@href, '{expected_regex}'))) )] | /html/body//a[re:test(@href, '{search_regex}') and not(re:test(@href, '{expected_regex}'))]")
	if nodes:
		messages.append(LintMessage("m-001", "Non-canonical Faded Page URL. Expected: [url]https://www.fadedpage.com/showbook.php?pid=<BOOK-ID>[/].", se.MESSAGE_TYPE_ERROR, filename, LintSubmessage.from_nodes(nodes)))

	search_regex = r"^https?://(.+\.)?gutenberg\.net\.au/"
	expected_regex = r"^https://www\.gutenberg\.net\.au(/|/.+\.html)$"
	nodes = dom.xpath(f"/package/metadata/*[( (re:test(., '{search_regex}') and not(re:test(., '{expected_regex}'))) or (re:test(@href, '{search_regex}') and not(re:test(@href, '{expected_regex}'))) )] | /html/body//a[re:test(@href, '{search_regex}') and not(re:test(@href, '{expected_regex}'))]")
	if nodes:
		messages.append(LintMessage("m-076", "Non-canonical Project Gutenberg Australia URL. Expected: [url]https://www.gutenberg.net.au/<PATH>/<FILENAME>.html[/] or [url]https://www.gutenberg.net.au/[/].", se.MESSAGE_TYPE_ERROR, filename, LintSubmessage.from_nodes(nodes)))

	search_regex = r"https?://books\.google\.com/"
	expected_regex = r"^https?://books\.google\.com/books\?id=[^/\?#&]+?$"
	nodes = dom.xpath(f"/package/metadata/*[( (re:test(., '{search_regex}') and not(re:test(., '{expected_regex}'))) or (re:test(@href, '{search_regex}') and not(re:test(@href, '{expected_regex}'))) )] | /html/body//a[re:test(@href, '{search_regex}') and not(re:test(@href, '{expected_regex}'))]")
	if nodes:
		messages.append(LintMessage("m-004", "Non-canonical Google Books URL. Expected: [url]https://books.google.com/books?id=<BOOK-ID>[/].", se.MESSAGE_TYPE_ERROR, filename, LintSubmessage.from_nodes(nodes)))

	search_regex = r"https?://www\.google\.com/books/"
	expected_regex = r"^https?://www\.google\.com/books/edition/[^/]+/[^/\?#&]+$"
	nodes = dom.xpath(f"/package/metadata/*[( (re:test(., '{search_regex}') and not(re:test(., '{expected_regex}'))) or (re:test(@href, '{search_regex}') and not(re:test(@href, '{expected_regex}'))) )] | /html/body//a[re:test(@href, '{search_regex}') and not(re:test(@href, '{expected_regex}'))]")
	if nodes:
		messages.append(LintMessage("m-060", "Non-canonical Google Books URL. Expected: [url]https://www.google.com/books/edition/<BOOK-NAME>/<BOOK-ID>[/].", se.MESSAGE_TYPE_ERROR, filename, LintSubmessage.from_nodes(nodes)))

	search_regex = r"^https?://((.+\.)?hathitrust\.org|hdl\.handle\.net)"
	expected_regex = r"^https://catalog\.hathitrust\.org/Record/[^/]+$"
	nodes = dom.xpath(f"/package/metadata/*[( (re:test(., '{search_regex}') and not(re:test(., '{expected_regex}'))) or (re:test(@href, '{search_regex}') and not(re:test(@href, '{expected_regex}'))) )] | /html/body//a[re:test(@href, '{search_regex}') and not(re:test(@href, '{expected_regex}'))]")
	if nodes:
		messages.append(LintMessage("m-005", "Non-canonical HathiTrust URL. Expected: [url]https://catalog.hathitrust.org/Record/<BOOK-ID>[/].", se.MESSAGE_TYPE_ERROR, filename, LintSubmessage.from_nodes(nodes)))

	search_regex = r"^https?://(.+\.)?gutenberg\.org/"
	expected_regex = r"^https://www\.gutenberg\.org(/|/ebooks/[0-9]+)$"
	nodes = dom.xpath(f"/package/metadata/*[( (re:test(., '{search_regex}') and not(re:test(., '{expected_regex}'))) or (re:test(@href, '{search_regex}') and not(re:test(@href, '{expected_regex}'))) )] | /html/body//a[re:test(@href, '{search_regex}') and not(re:test(@href, '{expected_regex}'))]")
	if nodes:
		messages.append(LintMessage("m-006", "Non-canonical Project Gutenberg URL. Expected: [url]https://www.gutenberg.org/ebooks/<BOOK-ID>[/] or [url]https://www.gutenberg.org/[/].", se.MESSAGE_TYPE_ERROR, filename, LintSubmessage.from_nodes(nodes)))

	# Search the `www.` subdomain specifically because we have a different check for the Wayback Machine, `web.archive.org`.
	# Some archive.org IDs may contains forward slashes!
	search_regex = r"^https?://(www\.)?archive\.org/"
	nodes = dom.xpath(f"/package/metadata/*[(re:test(., '{search_regex}') or re:test(@href, '{search_regex}')) and (re:test(., '/mode/|[\\?#&]|/$|^http://|^https://www\\.') or re:test(@href, '/mode/|[\\?#&]|/$|^http://|^https://www\\.'))] | /html/body//a[re:test(@href, '{search_regex}') and re:test(@href, '/mode/|[\\?#&]|/$|^http://|^https://www\\.')]")
	if nodes:
		messages.append(LintMessage("m-007", "Non-canonical Internet Archive URL. Expected: [url]https://archive.org/details/<BOOK-ID>[/].", se.MESSAGE_TYPE_ERROR, filename, LintSubmessage.from_nodes(nodes)))

	search_regex = r"^https?://web\.archive\.org/"
	expected_regex = r"^https://web\.archive\.org/web/[0-9]+/.+$"
	nodes = dom.xpath(f"/package/metadata/*[( (re:test(., '{search_regex}') and not(re:test(., '{expected_regex}'))) or (re:test(@href, '{search_regex}') and not(re:test(@href, '{expected_regex}'))) )] | /html/body//a[re:test(@href, '{search_regex}') and not(re:test(@href, '{expected_regex}'))]")
	if nodes:
		messages.append(LintMessage("m-043", "Non-canonical Wayback Machine URL. Expected: [url]https://web.archive.org/web/<DATE>/<ARCHIVED-URL>[/].", se.MESSAGE_TYPE_ERROR, filename, LintSubmessage.from_nodes(nodes)))

	search_regex = r"^https?://(.+\.)?wikipedia\.org/"
	expected_regex = r"^https://en\.wikipedia\.org/wiki/[^/]+$"
	nodes = dom.xpath(f"/package/metadata/*[( (re:test(., '{search_regex}') and not(re:test(., '{expected_regex}'))) or (re:test(@href, '{search_regex}') and not(re:test(@href, '{expected_regex}'))) )] | /html/body//a[re:test(@href, '{search_regex}') and not(re:test(@href, '{expected_regex}'))]")
	if nodes:
		messages.append(LintMessage("m-026", "Non-canonical Wikipedia URL. Expected: [url]https://en.wikipedia.org/wiki/<ARTICLE-ID>[/].", se.MESSAGE_TYPE_ERROR, filename, LintSubmessage.from_nodes(nodes)))

	# Note that SE URLs must have a trailing slash if referring to the homepage (i.e., `https://standardebook.org/`), but must *not* have a trailing slash otherwise.
	# SE URLs *may* have an anchor (`#`) as we may be referring to a single URL pointing to multiple page scans in the colophon (i.e., `https://standardebooks.org/ebooks/<AUTHOR>/<TITLE>#page-scans`).
	search_regex = r"https?://(.+\.)?standardebooks\.org/"
	expected_regex = r"https://standardebooks\.org(/|(/[a-z0-9\-_]+)+)($|[#\"<])"
	nodes = dom.xpath(f"/package/metadata/*[( (re:test(., '{search_regex}') and not(re:test(., '{expected_regex}'))) or (re:test(@href, '{search_regex}') and not(re:test(@href, '{expected_regex}'))) )] | /html/body//a[re:test(@href, '{search_regex}') and not(re:test(@href, '{expected_regex}'))]")
	if nodes:
		messages.append(LintMessage("m-054", "Non-canonical Standard Ebooks URL. Expected: [url]https://standardebooks.org/ebooks/<AUTHOR>/<TITLE>\\[/<CONTRIBUTOR> ...][/]. [hint]Hint: No trailing slash.[/hint]", se.MESSAGE_TYPE_ERROR, filename, LintSubmessage.from_nodes(nodes)))

	search_regex = r"^https?://(.+\.)?gutenberg\.ca/"
	expected_regex = r"^https://gutenberg\.ca/.+\.html$"
	nodes = dom.xpath(f"/package/metadata/*[( (re:test(., '{search_regex}') and not(re:test(., '{expected_regex}'))) or (re:test(@href, '{search_regex}') and not(re:test(@href, '{expected_regex}'))) )] | /html/body//a[re:test(@href, '{search_regex}') and not(re:test(@href, '{expected_regex}'))]")
	if nodes:
		messages.append(LintMessage("m-002", "Non-canonical Project Gutenberg Canada URL. Expected: [url]https://gutenberg.ca/<PATH>/<FILENAME>.html[/].", se.MESSAGE_TYPE_ERROR, filename, LintSubmessage.from_nodes(nodes)))

	# `pgdp.org` is their test/dev site, `pgdp.net` is the actual domain we want.
	# Exclude URLs ending in the `/ols/` as that was PGDP's old Open Library System, which is still the canonical source of some page scans.
	search_regex = r"^https?://(.+\.)?pgdp\.(net|org)/(?!ols/)"
	expected_regex = r"^https://www\.pgdp.net/.*$"
	nodes = dom.xpath(f"/package/metadata/*[( (re:test(., '{search_regex}') and not(re:test(., '{expected_regex}'))) or (re:test(@href, '{search_regex}') and not(re:test(@href, '{expected_regex}'))) )] | /html/body//a[re:test(@href, '{search_regex}') and not(re:test(@href, '{expected_regex}'))]")
	if nodes:
		messages.append(LintMessage("m-085", "Non-canonical PGDP URL. Expected: [url]https://www.pgdp.net/[/].", se.MESSAGE_TYPE_ERROR, filename, LintSubmessage.from_nodes(nodes)))

	return messages

def _get_selectors_and_rules(self: 'SeEpub') -> tuple[dict[str, str], list[str]]:
	"""
	Helper function used in `self.lint()`.

	Construct a set of CSS selectors and rules in `local.css`.

	INPUTS
	None

	OUTPUTS
	2-tuple (local_css_rules, duplicate_selectors) to be used by the `lint` function.
	"""

	def _recursive_helper(rules: cssutils.css.CSSRuleList, local_css_rules: dict[str, str], duplicate_selectors: list[str], single_selectors: list[str], top_level: bool):
		"""
		Because of the possibilty of nested `@supports` and `@media` at-rules, we need to use recursion to get to rules and selectors within at-rules. This function is the helper for `_get_selectors_and_rules()` and does the actual work.

		INPUTS
		rules: A `CSSStyleSheet` with the rules.
		local_css_rules: A dictionary where key = selector and value = rules.
		duplicate_selectors: Selectors which are counted as duplicates and will be warned about.
		single_selectors: Not multiple selectors separated by comma.
		top_level: Boolean set to `True` on first level of recursion and `False` thereafter.

		OUTPUTS
		2-tuple (local_css_rules, duplicate_selectors) to be used by the lint function.
		"""

		for rule in rules:
			# I.e. `@supports` or `@media`.
			if isinstance(rule, cssutils.css.CSSMediaRule):
				# Recurisive call to rules within CSSMediaRule.
				new_rules = _recursive_helper(rule.cssRules, local_css_rules, duplicate_selectors, single_selectors, False)

				# Then update `local_css_rules`. The duplicate and single selector lists aren't updated because anything within `CSSMediaRules` isn't counted as a duplicate.
				local_css_rules.update(new_rules[0])

			# Recursive end condition.
			if isinstance(rule, cssutils.css.CSSStyleRule):
				for selector in rule.selectorList:
					# Check for duplicate selectors.
					# We consider a selector a duplicate if it's a *top level* selector (i.e. we don't check within `@supports`) and *also* if it is a *single* selector (i.e. not multiple selectors separated by `,`).
					# For example `abbr{} abbr{}` would be a duplicate, but not `abbr{} abbr,p{}`.
					if "," not in rule.selectorText:
						if top_level:
							if selector.selectorText in single_selectors:
								duplicate_selectors.append(selector.selectorText)
							else:
								single_selectors.append(selector.selectorText)

					if selector.selectorText not in local_css_rules:
						local_css_rules[selector.selectorText] = ""

					local_css_rules[selector.selectorText] += rule.style.cssText + ";"

		return (local_css_rules, duplicate_selectors)

	local_css_rules: dict[str, str] = {} # A dict where key = selector and value = rules.
	duplicate_selectors: list[str] = []
	single_selectors: list[str] = []

	# `cssutils` doesn't understand `@supports`, but it *does* understand `@media`, so do a replacement here for the purposes of parsing.
	all_rules = cssutils.parseString(self.local_css.replace("@supports", "@media"), validate=False)

	# Initial recursive call.
	_recursive_helper(all_rules, local_css_rules, duplicate_selectors, single_selectors, True)

	return (local_css_rules, duplicate_selectors)

def files_not_in_spine(self: 'SeEpub') -> set[Path]:
	"""
	Check the spine against the actual files.

	INPUTS
	None.

	OUTPUTS
	Set of files not in the spine (typically an empty set).
	"""

	xhtml_files = set(self.content_path.glob("**/*.xhtml"))
	spine_files = set(self.spine_file_paths + [self.toc_path])
	return xhtml_files.difference(spine_files)

def _files_not_in_manifest(self: 'SeEpub') -> set[Path]:
	"""
	Check the manifest against the actual files.

	INPUTS
	None.

	OUTPUTS
	Set of files not in the manifest (typically an empty set).
	"""

	# Files that are present in the EPUB but need not be mentioned in the manifest.
	ignored_files = set(
		[self.metadata_file_path,
		 self.epub_root_path / "META-INF" / "container.xml",
		 self.epub_root_path / "mimetype"]
	)

	if not self.is_se_ebook:
		ignored_files.update(self.epub_root_path / name for name in (".git", ".gitignore", "production-notes.md", "se-lint-ignore.xml"))

	# Skip entering `.git` on white label books.
	all_files: set[Path] = set()
	for root, directories, filenames in self.epub_root_path.walk():
		if not self.is_se_ebook and root == self.epub_root_path and ".git" in directories:
			directories.remove(".git")

		for filename in filenames:
			path = root / filename
			if path not in ignored_files and not path.is_dir():
				all_files.add(path)

	manifest_files = [
		self.content_path / x.get_attr('href')
		for x in self.metadata_dom.xpath("/package/manifest/item")
	]

	return all_files.difference(manifest_files)

def css_pseudo_selectors(tokens: list[Node]) -> list[tuple[str, int]]:
	"""
	Return pseudo selectors and their line numbers, including those inside selector functions.
	"""

	selectors: list[tuple[str, int]] = []
	tokens = [token for token in tokens if not isinstance(token, Comment)]
	index = 0

	while index < len(tokens):
		token = tokens[index]

		if isinstance(token, LiteralToken) and token.value == ":":
			prefix = ":"
			line = cast(int, getattr(token, "source_line"))
			index += 1
			next_token = tokens[index] if index < len(tokens) else None

			if isinstance(next_token, LiteralToken) and next_token.value == ":":
				prefix += ":"
				index += 1

			if index < len(tokens) and isinstance(tokens[index], (IdentToken, FunctionBlock)):
				selector = tokens[index]

				if isinstance(selector, IdentToken):
					selectors.append((prefix + selector.lower_value, line))
				elif isinstance(selector, FunctionBlock):
					selectors.append((prefix + selector.name.lower(), line))

		current_token = tokens[index] if index < len(tokens) else None

		if isinstance(current_token, FunctionBlock):
			selectors.extend(css_pseudo_selectors(current_token.arguments))

		index += 1

	return selectors

def css_supports_features(tokens: list[Node], selector_tests: bool = False) -> set[tuple[str, str]]:
	"""
	Return property or pseudo selector tests guaranteed to succeed by a supports condition.
	"""

	tokens = [token for token in tokens if not isinstance(token, (WhitespaceToken, Comment))]
	if not tokens or isinstance(tokens[0], IdentToken):
		# Negated tests do not establish support for a feature.
		return set()

	tests: list[set[tuple[str, str]]] = []
	operators: list[str] = []
	for index, token in enumerate(tokens):
		if index % 2:
			if not isinstance(token, IdentToken) or token.value.lower() not in ("and", "or"):
				return set()

			operators.append(token.value.lower())
		else:
			properties: set[tuple[str, str]] = set()

			if isinstance(token, ParenthesesBlock):
				declaration = tinycss2.parser.parse_one_declaration(token.content, skip_comments=True)
				if isinstance(declaration, Declaration) and not selector_tests:
					# The CSV requirements use case-insensitive keyword values.
					value = tinycss2.serializer.serialize([item for item in declaration.value if not isinstance(item, (WhitespaceToken, Comment))]).lower()
					properties.add((declaration.lower_name, value))
					properties.add((declaration.lower_name, ""))
				else:
					properties = css_supports_features(token.content, selector_tests)
			elif selector_tests and isinstance(token, FunctionBlock) and token.name.lower() == "selector":
				properties = {(selector, "") for selector, _ in css_pseudo_selectors(token.arguments)}
			tests.append(properties)

	if len(operators) != len(tests) - 1 or len(set(operators)) > 1:
		return set()

	if "or" in operators:
		# Every alternative must guarantee a feature before its use is allowed.
		return tests[0].intersection(*tests[1:])

	return tests[0].union(*tests[1:])

def lint_css_whitelist(source_file: SourceFile, allowed_properties: dict[str, tuple[str, set[str]]], allowed_selectors: set[str]) -> list[LintMessage]:
	"""Check for invalid CSS properties, pseudo selectors, and functions."""

	submessages: list[LintSubmessage] = []
	selector_submessages: list[LintSubmessage] = []
	pseudo_element_submessages: list[LintSubmessage] = []
	function_submessages: list[LintSubmessage] = []
	# Pseudo-elements require two colons even when legacy single-colon syntax is supported.
	pseudo_elements = {
		"after", "backdrop", "before", "checkmark", "column", "cue", "cue-region", "details-content",
		"file-selector-button", "first-letter", "first-line", "grammar-error", "highlight", "marker",
		"part", "picker", "picker-icon", "placeholder", "scroll-button", "scroll-marker", "scroll-marker-group",
		"search-text", "selection", "slotted", "spelling-error", "target-text", "view-transition",
		"view-transition-group", "view-transition-group-children", "view-transition-image-pair",
		"view-transition-new", "view-transition-old",
	}
	pending: list[tuple[list[Node], set[tuple[str, str]], set[tuple[str, str]]]] = [(tinycss2.parser.parse_stylesheet(source_file.contents, skip_comments=True, skip_whitespace=True), set(), set())]

	while pending:
		rules, supported, supported_selectors = pending.pop()

		for rule in rules:
			if isinstance(rule, (AtRule, QualifiedRule)) and rule.content is not None:
				guard = supported
				selector_guard = supported_selectors
				# Carry guards into child blocks without exposing them to sibling rules.
				if isinstance(rule, AtRule) and rule.lower_at_keyword == "supports":
					guard = supported | css_supports_features(rule.prelude)
					selector_guard = supported_selectors | css_supports_features(rule.prelude, selector_tests=True)

				if isinstance(rule, QualifiedRule) or rule.lower_at_keyword == "supports":
					for selector, line in css_pseudo_selectors(rule.prelude):
						if selector.startswith(":") and not selector.startswith("::") and selector[1:] in pseudo_elements:
							pseudo_element_submessages.append(LintSubmessage(f"[css-selector]{escape(selector)}[/]", line))
						elif isinstance(rule, QualifiedRule) and selector not in allowed_selectors and (selector, "") not in supported_selectors:
							selector_submessages.append(LintSubmessage(f"[css-selector]{escape(selector)}[/]", line))

				pending.append((tinycss2.parser.parse_blocks_contents(rule.content, skip_comments=True, skip_whitespace=True), guard, selector_guard))

			elif isinstance(rule, Declaration):
				# Allow format() and url(), including unquoted URL tokens.
				if any(isinstance(token, FunctionBlock) and token.name.lower() not in ("url", "format") for token in rule.value):
					value = tinycss2.serializer.serialize([item for item in rule.value if not isinstance(item, (WhitespaceToken, Comment))]).lower()
					if (rule.lower_name, value) not in supported:
						text = f"[css]{escape(rule.name)}: {escape(tinycss2.serializer.serialize(rule.value).strip())}[/]"
						function_submessages.append(LintSubmessage(text, cast(int, getattr(rule, "source_line"))))

				approval = allowed_properties.get(rule.lower_name)
				requirement, allowed_values = approval or ("", set())

				if requirement:
					valid = any((parts[0].strip(), parts[2].strip()) in supported for parts in (alternative.partition(":") for alternative in requirement.split(",")))
				else:
					valid = approval is not None or any(name == rule.lower_name for name, _ in supported)

				unsupported_value = False
				value = ""

				if allowed_values:
					# Restricted values require a guard testing the actual declaration value.
					value = tinycss2.serializer.serialize([item for item in rule.value if not isinstance(item, (WhitespaceToken, Comment))]).lower()
					unsupported_value = value not in allowed_values and (rule.lower_name, value) not in supported
					valid = valid and not unsupported_value

				if not valid:
					if unsupported_value:
						text = f"[css]{escape(rule.name)}: {escape(tinycss2.serializer.serialize(rule.value).strip())}[/]"
					else:
						text = f"[css-property]{escape(rule.name)}[/]"

					submessages.append(LintSubmessage(text, cast(int, getattr(rule, "source_line"))))

	messages: list[LintMessage] = []

	if submessages:
		messages.append(LintMessage("c-007", "Illegal CSS property. [hint]Hint: Place exotic CSS properties inside [css]@supports()[/] blocks and ensure rendering is acceptable when that CSS is inactive.[/hint]", se.MESSAGE_TYPE_ERROR, source_file.filename, sorted(submessages, key=lambda item: item.line_num or 0)))

	if selector_submessages:
		messages.append(LintMessage("c-028", "Illegal CSS selector. [hint]Hint: Place exotic CSS selectors inside [css]@supports selector()[/] blocks and ensure rendering is acceptable when that CSS is inactive.[/hint]", se.MESSAGE_TYPE_ERROR, source_file.filename, sorted(selector_submessages, key=lambda item: item.line_num or 0)))

	if pseudo_element_submessages:
		messages.append(LintMessage("c-029", "CSS pseudo-element prefixed with only one [css-selector]:[/].", se.MESSAGE_TYPE_ERROR, source_file.filename, sorted(pseudo_element_submessages, key=lambda item: item.line_num or 0)))

	if function_submessages:
		messages.append(LintMessage("c-030", "Illegal CSS function. [hint]Hint: Place CSS functions inside [css]@supports()[/] blocks and ensure rendering is acceptable when that CSS is inactive.[/hint]", se.MESSAGE_TYPE_ERROR, source_file.filename, sorted(function_submessages, key=lambda item: item.line_num or 0)))

	return messages

def _lint_css_checks(self: 'SeEpub', local_css_path: Path, abbr_with_whitespace: list[str]) -> list[LintMessage]:
	"""
	Process main CSS checks.

	INPUTS
	self
	local_css_path: Path to `local.css` file.
	abbr_with_whitespace: List of `abbr` selectors.

	OUTPUTS
	A list of `LintMessage` objects.
	"""
	messages: list[LintMessage] = []

	source_file = SourceFile(local_css_path, self.local_css)

	# lxml has not implemented the following in cssselect: `*:first-of-type`, `*:last-of-type`, `*:nth-of-type`, `*:nth-last-of-type`, `*:only-of-type` *but only when used on `*`*. This includes for example: `section [epub|type~="test"]:first-of-type` (note the `*` is implicit).
	# Therefore we can't simplify them in build or test against them.
	matches = source_file.findall(r"(?:^| )(?:[^a-z\s][^\s]+?|\*|):(?:first-of-type|last-of-type|nth-of-type|nth-last-of-type|only-of-type)", flags=regex.MULTILINE)

	if matches:
		messages.append(LintMessage("c-001", "Illegal selector. [hint]Hint: Applying [css-selector]:first-of-type[/], [css-selector]:last-of-type[/], [css-selector]:nth-of-type[/] [css-selector]:nth-last-of-type[/], or [css-selector]:only-of-type[/] to [css-selector]*[/] isn’t implemented in the SE toolset. Instead of targeting [css-selector]*[/], target an element, like [css-selector]p[/]. Remember that [css-selector]*[/] may be implicit.[/hint]", se.MESSAGE_TYPE_ERROR, local_css_path, LintSubmessage.from_matches(matches, formatting_tag="css-selector")))

	# If we select on the `xml` namespace, make sure we define the namespace in the CSS, otherwise the selector won't work.
	# We do this using a regex and not with cssutils, because cssutils will barf in this particular case and not even record the selector.
	matches = source_file.findall(r"\[\s*xml\s*\|.+\]")
	if matches and "@namespace xml \"http://www.w3.org/XML/1998/namespace\";" not in self.local_css:
		messages.append(LintMessage("c-003", "[css-selector]\\[xml|attr][/] selector in CSS, but no XML namespace declared. [hint]Hint: Add [css]@namespace xml \"http://www.w3.org/XML/1998/namespace\";[/] to the top of this CSS file.[/hint]", se.MESSAGE_TYPE_ERROR, local_css_path, LintSubmessage.from_matches(matches, formatting_tag="css-selector")))

	if abbr_with_whitespace:
		matches: list[tuple[str, int]] = []
		for selector in abbr_with_whitespace:
			matches += source_file.find_selector(selector)

		messages.append(LintMessage("c-005", "Illegal [css]white-space: nowrap;[/] applied to [css-selector]abbr[/] selector.", se.MESSAGE_TYPE_ERROR, local_css_path, LintSubmessage.from_matches(matches, formatting_tag="css-selector")))

	matches = source_file.findall(r"text-align:\s*left\s*;")
	if matches:
		messages.append(LintMessage("c-016", "Illegal [css]text-align: left;[/]. [hint]Hint: use [css]text-align: initial;[/] instead.[/hint]", se.MESSAGE_TYPE_ERROR, local_css_path, LintSubmessage.from_matches(matches, formatting_tag="css")))

	matches = source_file.findall(r"[a-z\-]+\s*:\s*[0-9\.]\s?rem;")
	if matches:
		messages.append(LintMessage("c-022", "Illegal [val]rem[/] unit. [hint]Hint: use [val]em[/] instead.[/hint]", se.MESSAGE_TYPE_ERROR, local_css_path, LintSubmessage.from_matches(matches, formatting_tag="css")))

	matches = source_file.findall(r"font-size\s*:\s*[0-9\.]+(?![0-9\.]|em|ex)")
	if matches:
		messages.append(LintMessage("c-023", "Illegal unit used to set [css-property]font-size[/]. [hint]Hint: Use [val]em[/] units.[/hint]", se.MESSAGE_TYPE_ERROR, local_css_path, LintSubmessage.from_matches(matches, formatting_tag="css")))

	matches = source_file.findall(r"line-height\s*:\s*[0-9\.]+(?!;|[0-9\.]+)")
	if matches:
		messages.append(LintMessage("c-024", "Illegal unit used to set [css-property]line-height[/]. [hint]Hint: [css-property]line-height[/] is set without any units.[/hint]", se.MESSAGE_TYPE_ERROR, local_css_path, LintSubmessage.from_matches(matches, formatting_tag="css")))

	# Allow `max-height` in percentages which is useful because the percentage may refer to a parent container.
	matches = source_file.findall(r"(?<!max-)(height|\stop|\sbottom)\s*:\s*[0-9\.]+%")
	if matches:
		messages.append(LintMessage("c-025", "Illegal percent unit used to set [css-property]height[/] or positioning property. [hint]Hint: Use [val]vh[/] to specify vertical-oriented properties like [css-property]height[/] or [css-property]position[/].[/hint]", se.MESSAGE_TYPE_ERROR, local_css_path, LintSubmessage.from_matches(matches, formatting_tag="css")))

	matches = source_file.findall(r"font-size: 0?\.[0-9]+")
	if matches:
		messages.append(LintMessage("c-027", "Illegal [css-property]font-size[/] below [val]1[/].", se.MESSAGE_TYPE_ERROR, local_css_path, LintSubmessage.from_matches(matches, formatting_tag="css")))

	return messages

def _update_missing_styles(filename: Path, dom: EasyXmlTree, local_css: dict[str, bool]) -> list[EasyXmlElement]:
	"""
	Identify any missing CSS styles in the file being checked.

	INPUTS
	filename: the name of the file being checked.
	dom: The DOM of the file being checked.
	local_css: Dictionary containing several flags concerning the local CSS.

	OUTPUTS
	List of styles used in this file but missing from local CSS.
	"""

	missing_styles: list[EasyXmlElement] = []

	if not local_css["has_elision_style"]:
		missing_styles += dom.xpath("/html/body//span[contains(@class, 'elision')]")

	# Check to see if we included poetry or verse without the appropriate styling.
	if filename.name not in IGNORED_FILENAMES:
		nodes = dom.xpath("/html/body//*[re:test(@epub:type, 'z3998:(poem|verse|song|hymn|lyrics)')][./p/span]")
		for node in nodes:
			if "z3998:poem" in node.get_attr("epub:type") and not local_css["has_poem_style"]:
				missing_styles.append(node)

			if "z3998:verse" in node.get_attr("epub:type") and not local_css["has_verse_style"]:
				missing_styles.append(node)

			if "z3998:song" in node.get_attr("epub:type") and not local_css["has_song_style"]:
				missing_styles.append(node)

			if "z3998:hymn" in node.get_attr("epub:type") and not local_css["has_hymn_style"]:
				missing_styles.append(node)

			if "z3998:lyrics" in node.get_attr("epub:type") and not local_css["has_lyrics_style"]:
				missing_styles.append(node)

		# Check frontmatter for missing styling.
		nodes = dom.xpath("/html/body//*[re:test(@epub:type, 'epigraph') and not(.//h2)]")
		for node in nodes:
			if not local_css["has_epigraph_style"]:
				missing_styles.append(node)

		# Check for missing dedication styling, but not if the dedication is in a `<header>` as those are typically unstyled.
		nodes = dom.xpath("/html/body//*[re:test(@epub:type, 'dedication') and not(re:test(@epub:type, 'z3998:(poem|verse|hymn|song)')) and not(./ancestor::header) and not(.//h2) and not(count(.//p) > 3)]")
		for node in nodes:
			if not local_css["has_dedication_style"]:
				missing_styles.append(node)

	return missing_styles

def _lint_image_checks(self: 'SeEpub', filename: Path) -> list[LintMessage]:
	"""
	Process image checks.

	INPUTS
	self
	filename: The name of the file being processed.

	OUTPUTS
	A list of `LintMessage` objects.
	"""
	messages: list[LintMessage] = []

	if filename.suffix == ".jpeg":
		messages.append(LintMessage("f-011", "JPEG files must end in [path].jpg[/].", se.MESSAGE_TYPE_ERROR, filename))
	elif filename.suffix == ".tiff":
		messages.append(LintMessage("f-012", "TIFF files must end in [path].tif[/].", se.MESSAGE_TYPE_ERROR, filename))

	# Run some general tests on images, but skip the cover source since it's an exception to all of these rules.
	if "cover.source" not in filename.name:
		try:
			image = Image.open(filename)
		except UnidentifiedImageError as ex:
			raise se.InvalidFileException(f"Couldn’t identify image type of [path][link=file://{filename}]{filename.name}[/][/].") from ex

		# Check the source cover image.
		if self.path / "images" / "cover.jpg" == filename:
			if image.size != (se.COVER_WIDTH, se.COVER_HEIGHT):
				messages.append(LintMessage("f-017", f"[path][link=file://{self.path / "images/cover.jpg"}]cover.jpg[/][/] must be exactly {se.COVER_WIDTH} × {se.COVER_HEIGHT}.", se.MESSAGE_TYPE_ERROR, filename))

		# Run some tests on distributable images in `./src/epub/images/` and the cover.
		if filename.is_relative_to(self.content_path / "images") or (self.path / "images" / "cover.jpg" == filename):
			if os.path.getsize(filename) > 1500000: # 1.5MB.
				messages.append(LintMessage("f-016", "Image more than 1.5MB in size.", se.MESSAGE_TYPE_ERROR, filename))

			# Make sure distributable images have reasonable dimensions.
			# We check SVGs later on in a separate check.
			if image.size[0] * image.size[1] > 4000000:
				messages.append(LintMessage("f-018", "Image greater than 4,000,000 pixels square in dimension.", se.MESSAGE_TYPE_ERROR, filename))

			if filename.suffix == ".png" and not se.images.has_transparency(image):
				messages.append(LintMessage("f-019", "[path].png[/] file without transparency. [hint]Hint: If an image doesn’t have transparency, it should be saved as a [path].jpg[/].[/hint]", se.MESSAGE_TYPE_ERROR, filename))

	return messages

def _lint_svg_checks(self: 'SeEpub', source_file: SourceFile, svg_dom: EasyXmlTree, root: str) -> list[LintMessage]:
	"""
	Perform several checks on SVG files.

	INPUTS
	self
	source_file: The SVG file being checked.
	svg_dom: The DOM of the SVG file being checked.
	root: The top-level directory.

	OUTPUTS
	A list of `LintMessage` objects.
	"""

	filename = source_file.filename
	messages: list[LintMessage] = []

	if f"{os.sep}src{os.sep}images{os.sep}" not in root:
		if self.cover_path and filename.name == self.cover_path.name:
			# Check that cover is in all caps.
			nodes = svg_dom.xpath("//text[re:test(., '[a-z]')]")
			if nodes:
				messages.append(LintMessage("s-002", "Lowercase letters in cover. [hint]Hint: Cover text must be all uppercase.[/hint]", se.MESSAGE_TYPE_ERROR, filename, LintSubmessage.from_nodes(nodes)))

		# Check that titlepage is in all caps.
		if filename.name == "titlepage.svg":
			nodes = svg_dom.xpath("//text[re:test(., '[a-z]') and not(text()='translated by' or text()='illustrated by' or text()='and')]")
			if nodes:
				messages.append(LintMessage("s-003", "Lowercase letters in titlepage. [hint]Hint: Titlepage text must be all uppercase except [text]translated by[/] and [text]illustrated by[/].[/hint]", se.MESSAGE_TYPE_ERROR, filename, LintSubmessage.from_nodes(nodes)))

	if self.cover_path and filename.name == self.cover_path.name:
		# Ensure the producer has built the cover.
		# The default cover image is a white background which when encoded to base64 begins with 299 characters and then has a long string of `A`s.
		if svg_dom.xpath("//image[re:test(@xlink:href, '^.{299}A{50,}')]"):
			messages.append(LintMessage("m-063", "Cover image has not been built.", se.MESSAGE_TYPE_ERROR, filename))

	try:
		svg_dimensions = svg_dom.xpath("/svg/@viewBox", str)[0].split()

		try:
			# Make sure images have reasonable dimensions
			if float(svg_dimensions[2]) * float(svg_dimensions[3]) > 4000000:
				messages.append(LintMessage("f-018", "Image greater than 4,000,000 pixels square in dimension.", se.MESSAGE_TYPE_ERROR, filename))
			# Make sure dimensions are integers
			if "." in svg_dimensions[2] or "." in svg_dimensions[3]:
				messages.append(LintMessage("x-022", "Illegal fractions in SVG [attr]@viewBox[/] attribute.", se.MESSAGE_TYPE_ERROR, filename))
		except Exception as ex:
			raise se.InvalidFileException(f"Couldn’t parse SVG [attr]@viewBox[/] attribute in [path][link=file://{filename.resolve()}]{filename}[/][/].") from ex
	except IndexError:
		# No viewbox.
		pass

	# Check for illegal `transform` or `id` attributes.
	nodes = svg_dom.xpath("//*[@transform or @id]")
	if nodes:
		invalid_transform_attributes: list[LintSubmessage] = []
		invalid_id_attributes: list[LintSubmessage] = []
		for node in nodes:
			if node.get_attr("transform"):
				invalid_transform_attributes.append(LintSubmessage(f"transform=\"{node.get_attr("transform")}\"", node.sourceline))

			if node.get_attr("id"):
				invalid_id_attributes.append(LintSubmessage(f"id=\"{node.get_attr("id")}\"", node.sourceline))

		if invalid_transform_attributes:
			messages.append(LintMessage("x-003", "Illegal [attr]@transform[/] attribute. [hint]Hint: SVGs should be optimized to remove use of [attr]@transform[/]. Try using Inkscape to save as an “optimized SVG”.[/hint]", se.MESSAGE_TYPE_ERROR, filename, invalid_transform_attributes))

		if invalid_id_attributes:
			messages.append(LintMessage("x-014", "Illegal [attr]@id[/] attribute.", se.MESSAGE_TYPE_ERROR, filename, invalid_id_attributes))

	# Check for `fill: #000` which should simply be removed.
	nodes = svg_dom.xpath("//*[contains(@fill, '#000') or contains(translate(@style, ' ', ''), 'fill:#000')]")
	if nodes:
		messages.append(LintMessage("x-004", "Illegal [xml]style=\"fill: #000\"[/] or [xml]fill=\"#000\"[/].", se.MESSAGE_TYPE_ERROR, filename, LintSubmessage.from_node_tags(nodes)))

	# Check for illegal `height` or `width` on root `<svg>` element.
	if filename.name != "logo.svg": # Do as I say, not as I do...
		nodes = svg_dom.xpath("/svg[@height or @width]")
		if nodes:
			messages.append(LintMessage("x-005", "Illegal [attr]@height[/] or [attr]@width[/] attribute on root [xml]<svg>[/] element. [hint]Hint: Size SVGs using the [attr]@viewBox[/] attribute only.[/hint]", se.MESSAGE_TYPE_ERROR, filename, LintSubmessage.from_node_tags(nodes)))

	nodes = svg_dom.xpath("/svg[not(@viewBox)]")
	if nodes:
		messages.append(LintMessage("x-006", "SVG root without [attr]@viewBox[/] attribute. [hint]Hint: [attr]@viewBox[/] must be correctly capitalized.[/hint]", se.MESSAGE_TYPE_ERROR, filename, LintSubmessage.from_node_tags(nodes)))

	return messages

def _lint_special_file_checks(self: 'SeEpub', source_file: SourceFile, dom: EasyXmlTree, ebook_flags: dict[str, bool], special_file: str) -> list[LintMessage]:
	"""
	Process error checks in “special” `.xhtml` files.

	INPUTS
  self
	source_file: The source file being checked.
	dom: The DOM of the file being checked.
	ebook_flags: A dictionary containing ebook information.
	special_file: A string identifying the type of special file being checked.

	OUTPUTS
	A list of `LintMessage` objects.
	"""

	messages: list[LintMessage] = []
	filename = source_file.filename
	source_links = self.metadata_dom.xpath("/package/metadata/dc:source/text()", str)
	missing_source_links: list[str] = []

	if self.is_se_ebook and special_file in ("colophon", "imprint"):
		# Check that links back to sources are represented correctly.
		nodes = dom.xpath("/html/body//a[re:test(@href, '^https://[^\"]*?hathitrust\\.org') and re:test(text(), '[Hh]athi') and not(text()='HathiTrust Digital Library')]")
		if nodes:
			messages.append(LintMessage("m-041", "Hathi Trust link text must be exactly [text]HathiTrust Digital Library[/].", se.MESSAGE_TYPE_ERROR, filename, LintSubmessage.from_nodes(nodes)))

		nodes = dom.xpath("/html/body//a[re:test(@href, '^https://www\\.pgdp\\.net') and text()!='Distributed Proofreaders']")
		if nodes:
			messages.append(LintMessage("m-071", "Contributor name must be [text]Distributed Proofreaders[/].", se.MESSAGE_TYPE_ERROR, filename, LintSubmessage.from_nodes(nodes)))

		nodes = dom.xpath("/html/body//a[re:test(@href, '^https://www\\.pgdp\\.org/ols\\b') and text()!='Distributed Proofreaders Open Library System']")
		if nodes:
			messages.append(LintMessage("m-071", "Contributor name must be [text]Distributed Proofreaders Open Library System[/].", se.MESSAGE_TYPE_ERROR, filename, LintSubmessage.from_nodes(nodes)))

		nodes = dom.xpath("/html/body//a[re:test(@href, '^https://www\\.pgdpcanada\\.net') and text()!='Distributed Proofreaders Canada']")
		if nodes:
			messages.append(LintMessage("m-071", "Contributor name must be [text]Distributed Proofreaders Canada[/].", se.MESSAGE_TYPE_ERROR, filename, LintSubmessage.from_nodes(nodes)))

		nodes = dom.xpath("/html/body//a[re:test(@href, '^https://www\\.fadedpage\\.com') and not(text()='Faded Page')]")
		if nodes:
			messages.append(LintMessage("m-071", "Contributor name must be [text]Faded Page[/].", se.MESSAGE_TYPE_ERROR, filename, LintSubmessage.from_nodes(nodes)))

		nodes = dom.xpath("/html/body//a[re:test(@href, '^https://en\\.wikisource\\.org/') and not(text()='Wikisource')]")
		if nodes:
			messages.append(LintMessage("m-071", "Contributor name must be [text]Wikisource[/].", se.MESSAGE_TYPE_ERROR, filename, LintSubmessage.from_nodes(nodes)))

		nodes = dom.xpath("/html/body//p[re:test(., '\\ba transcription\\b') and ./a[contains(@href, '#transcriptions')]]")
		if nodes:
			messages.append(LintMessage("t-071", "Multiple transcriptions listed, but preceding text is [text]a transcription[/].", se.MESSAGE_TYPE_ERROR, filename, LintSubmessage.from_nodes(nodes)))

	if self.is_se_ebook and special_file == "colophon":
		# Compare ebook producer identity links in both directions, excluding name authority records.
		colophon_contributor_urls: dict[str, set[str]] = defaultdict(set)
		for node in dom.xpath("/html/body//a[@href]"):
			url = node.get_attr("href")
			parsed_url = urlsplit(url)
			if parsed_url.netloc != "id.loc.gov" or not parsed_url.path.startswith("/authorities/names/"):
				colophon_contributor_urls[" ".join(node.inner_text().split())].add(url)

		mismatched_contributors: list[EasyXmlElement] = []
		colophon_text = " ".join("".join(dom.xpath("/html/body//text()", str)).split())
		for node in self.metadata_dom.xpath("/package/metadata/dc:contributor[concat('#', @id) = /package/metadata/meta[@property='role' and text()='bkp']/@refines]"):
			# Contributors absent from the colophon do not need matching links there.
			contributor_name = " ".join(node.inner_text().split())
			if not contributor_name or not regex.search(fr"(?<!\w){regex.escape(contributor_name)}(?!\w)", colophon_text):
				continue

			refines = se.easy_xml.escape_xpath(f"#{node.get_attr('id')}")
			metadata_contributor_urls: set[str] = set()
			# Contributor websites can use schema:url instead of schema:sameAs.
			for link in self.metadata_dom.xpath(f"/package/metadata/link[@refines={refines} and (@rel='schema:sameAs' or @rel='schema:url')]"):
				url = link.get_attr("href")
				parsed_url = urlsplit(url)
				if parsed_url.netloc != "id.loc.gov" or not parsed_url.path.startswith("/authorities/names/"):
					metadata_contributor_urls.add(url)

			if metadata_contributor_urls != colophon_contributor_urls[contributor_name]:
				mismatched_contributors.append(node)

		if mismatched_contributors:
			messages.append(LintMessage("m-107", "Contributor has a [val]schema:url[/] or [val]schema:sameAs[/] element in the metadata but isn’t linked in the colophon, or vice versa.", se.MESSAGE_TYPE_ERROR, self.metadata_file_path, LintSubmessage.from_nodes(mismatched_contributors)))

		if self.metadata_dom.xpath("/package/metadata/meta[@property='role' and text()='trl']"):
			if "translated from" not in colophon_text:
				messages.append(LintMessage("m-025", "Translator found in metadata, but no [text]translated from LANG[/] block in colophon.", se.MESSAGE_TYPE_ERROR, filename))
			# Only accept dates in the translation statement, before the translator credit.
			elif not regex.search(r"\btranslated from\b(?:(?!\bby\b)[^.!?;])*?\b(?:in [0-9]{1,4}|between [0-9]{1,4} and [0-9]{1,4})\b", colophon_text):
				messages.append(LintMessage("m-072", "Translator found in metadata, but no translation year in colophon.", se.MESSAGE_TYPE_ERROR, filename))

		identifier = (self.identifier or "").replace('https://', '')
		# We can have:
		# 1. The identifier at the final ebook link, which must have a `@href` that exactly matches the identifier *and* text that matches the identifier.
		# 2. The identifier in a page scans link in the case of multiple page scans, in which case the identifier must match but an anchor is allowed after the identifier.
		nodes = dom.xpath(f"/html/body//a[re:test(@href, '^https?://standardebooks.org/ebooks/') and (not(re:test(@href, '^https://{identifier}(#.+)?$')) or (not(contains(@href, '#')) and text()!='{identifier}'))]")
		if nodes:
			messages.append(LintMessage("m-035", "Unexpected S.E. identifier in colophon.", se.MESSAGE_TYPE_ERROR, filename, LintSubmessage.from_nodes(nodes)))

		# Check if we forgot to fill any variable slots.
		missing_colophon_vars = [match for var in SE_VARIABLES if (match := source_file.search(fr"\b{var}\b")) is not None]
		if missing_colophon_vars:
			messages.append(LintMessage("m-036", "Variable not replaced with value.", se.MESSAGE_TYPE_ERROR, filename, LintSubmessage.from_matches(missing_colophon_vars)))

		# Are the sources represented correctly?
		# We don't have a standard yet for more than two sources (transcription and scan) so just ignore that case for now.
		# We can't merge this with the imprint check because imprint doesn't have `<br/>` between `the`.

		if not ebook_flags["has_multiple_transcriptions"] and not ebook_flags["has_other_sources"]:
			for link in source_links:
				if "gutenberg.org" in link and f"<a href=\"{link}\">Project Gutenberg</a>" not in source_file.contents:
					missing_source_links.append(f"<a href=\"{link}\">Project Gutenberg</a>")

		if not ebook_flags["has_multiple_page_scans"] and not ebook_flags["has_other_sources"]:
			for link in source_links:
				if "hathitrust.org" in link and f"the<br/>\n\t\t\t<a href=\"{link}\">HathiTrust Digital Library</a>" not in source_file.contents:
					missing_source_links.append(f"the<br/> <a href=\"{link}\">HathiTrust Digital Library</a>")

				if "archive.org" in link and f"the<br/>\n\t\t\t<a href=\"{link}\">Internet Archive</a>" not in source_file.contents:
					missing_source_links.append(f"the<br/> <a href=\"{link}\">Internet Archive</a>")

				if ("books.google.com" in link or "www.google.com/books/" in link) and f"<a href=\"{link}\">Google Books</a>" not in source_file.contents:
					missing_source_links.append(f"<a href=\"{link}\">Google Books</a>")

		if missing_source_links:
			messages.append(LintMessage("m-037", "Expected transcription/page scan source link not found.", se.MESSAGE_TYPE_ERROR, filename, [LintSubmessage(f"Expected: {text}") for text in missing_source_links]))

		# Is there a page scan link in the colophon, but missing in the metadata?
		missing_page_scan_links: list[EasyXmlElement] = []
		for node in dom.xpath("/html/body//a[re:test(@href, '(gutenberg\\.org/ebooks/[0-9]+|hathitrust\\.org|/archive\\.org|books\\.google\\.com|www\\.google\\.com/books/)')]"):
			if not self.metadata_dom.xpath(f"/package/metadata/dc:source[contains(text(), {se.easy_xml.escape_xpath(node.get_attr("href"))})]"):
				missing_page_scan_links.append(node)

		if missing_page_scan_links:
			messages.append(LintMessage("m-059", "Link found in colophon, but missing matching [xhtml]<dc:source>[/] element in metadata.", se.MESSAGE_TYPE_ERROR, filename, LintSubmessage.from_nodes(missing_page_scan_links)))

		if ebook_flags["has_multiple_transcriptions"] and not dom.xpath("/html/body//a[contains(@href, '#transcriptions')]"):
			messages.append(LintMessage("m-074", "Multiple transcriptions found in metadata, but no link to [text]EBOOK_URL#transcriptions[/].", se.MESSAGE_TYPE_ERROR, filename))

		if ebook_flags["has_multiple_page_scans"] and not dom.xpath("/html/body//a[contains(@href, '#page-scans')]"):
			messages.append(LintMessage("m-075", "Multiple page scans found in metadata, but no link to [text]EBOOK_URL#page-scans[/].", se.MESSAGE_TYPE_ERROR, filename))

		# Check for era abbreviations that should use BC and AD in the colophon.
		nodes = dom.xpath("/html/body//abbr[. = 'BCE' or . = 'CE']")
		if nodes:
			messages.append(LintMessage("s-109", "[text]BCE[/] or [text]CE[/] in colophon. [hint]Hint: Use [text]BC[/] or [text]AD[/] instead.[/hint]", se.MESSAGE_TYPE_ERROR, filename, LintSubmessage.from_nodes(nodes)))

		# Check for centuries written with words instead of numeric ordinals.
		nodes = dom.xpath("/html/body//*[text()[re:test(., ' [a-z]+ century', 'i')]]")
		if nodes:
			messages.append(LintMessage("s-099", "Century not written with numeric ordinals. [hint]Hint: E.g. [text]3rd century[/], not [text]third century[/].[/hint]", se.MESSAGE_TYPE_ERROR, filename, LintSubmessage.from_nodes(nodes)))

		# Check for dates without a `<time>` wrapper.
		nodes = dom.xpath("/html/body//p[text()[re:test(., '\\b\\d{3,4}\\s')][not(following-sibling::abbr[1][re:test(., '^BCE?$')])]]")
		if nodes:
			messages.append(LintMessage("s-105", "Date without parent [xhtml]<time>[/] element.", se.MESSAGE_TYPE_ERROR, filename, LintSubmessage.from_nodes(nodes)))

		# A range of years for published should be `published between X and Y`.
		nodes = dom.xpath(f"/html/body//p[re:test(., '\\b(published|completed) (in|between|circa) [0-9]+{se.WORD_JOINER}?–{se.WORD_JOINER}?[0-9]+\\b')]")
		if nodes:
			messages.append(LintMessage("m-081", "When a work was published or completed between a range of years, the text must be [text]between year1 and year2[/].", se.MESSAGE_TYPE_ERROR, filename, LintSubmessage.from_nodes(nodes)))

		# Check for wrong grammar filled in from template.
		nodes = dom.xpath("/html/body//a[starts-with(@href, 'https://books.google.com/') or starts-with(@href, 'https://www.google.com/books/')][(preceding-sibling::text()[normalize-space(.)][1])[re:test(., '\\bthe$')]]")
		if nodes:
			messages.append(LintMessage("s-016", "Incorrect [text]the[/] before Google Books link.", se.MESSAGE_TYPE_ERROR, filename, [LintSubmessage("the<br/>\n" + node.to_string(), node.sourceline) for node in nodes]))

		# Check that we have `<br/>`s at the end of lines.
		# First, check for `<b>` or `<a>` elements that are preceded by a newline but not by a `<br>`.
		nodes = dom.xpath("/html/body/section/p/*[ (name()='b' or name()='a' or name()='time') and (preceding-sibling::node()[1])[contains(., '\n')] and (not((preceding-sibling::node()[2])[self::br]) or (normalize-space(preceding-sibling::node()[1]) and re:test(preceding-sibling::node()[1], '\\n\\s*$'))) ]")
		# Next, check for text nodes that contain newlines but are not preceded by `<br>`s.
		nodes += dom.xpath("/html/body/section/p/text()[re:test(., '^\n') and normalize-space(.) and (preceding-sibling::node()[1])[not(self::br)]]/ancestor::*[1]")

		if nodes:
			messages.append(LintMessage("s-053", "Colophon line not preceded by [xhtml]<br/>[/].", se.MESSAGE_TYPE_ERROR, filename, LintSubmessage.from_nodes(nodes)))

		nodes = dom.xpath("/html/body//b[re:test(., 'anonymous', 'i') and re:test(@epub:type, 'z3998:.*?name')]")
		if nodes:
			messages.append(LintMessage("s-092", "Anonymous contributor with [val]z3998:*-name[/] semantic.", se.MESSAGE_TYPE_ERROR, filename, LintSubmessage.from_nodes(nodes)))

		# Check for anonymous volunteers misrepresented in the colophon. Note that we only match SE producers and transcribers, because a cover art artist can also be anonymous but they're not volunteers.
		nodes = dom.xpath("/html/body//b[re:test(., 'anonymous', 'i') and text() != 'An Anonymous Volunteer' and (preceding-sibling::a[@href='https://standardebooks.org'])]")
		if nodes:
			messages.append(LintMessage("s-100", "Anonymous digital contributor value not exactly [text]An Anonymous Volunteer[/].", se.MESSAGE_TYPE_ERROR, filename, LintSubmessage.from_nodes(nodes)))

		# Check for primary contributors misrepresented in the colophon. these differ from ebook production volunteers.
		nodes = dom.xpath("/html/body//b[re:test(., 'anonymous', 'i') and text() != 'Anonymous' and (preceding-sibling::node()[contains(., 'The cover page')] or preceding-sibling::i[contains(@epub:type, 'se:name.publication')])]")
		if nodes:
			messages.append(LintMessage("s-101", "Anonymous primary contributor value not exactly [text]Anonymous[/].", se.MESSAGE_TYPE_ERROR, filename, LintSubmessage.from_nodes(nodes)))

		# Is there a comma after a producer name, if there's only two producers?
		nodes = dom.xpath("/html/body/section/p/*[name()='b' or name()='a'][(following-sibling::node()[1])[normalize-space(.)=', and']][(preceding-sibling::*[1])[name()='br']]")
		if nodes:
			messages.append(LintMessage("t-006", "Comma after producer name, but there are only two producers.", se.MESSAGE_TYPE_ERROR, filename, LintSubmessage.from_nodes(nodes)))

		# Check that the formula changed from the default if we added `various sources`.
		if ebook_flags["has_multiple_transcriptions"] or ebook_flags["has_multiple_page_scans"]:
			nodes = dom.xpath("/html/body//a[text() = 'various sources' and not(re:test(preceding-sibling::br[1]/preceding-sibling::node()[1], '(digital scans|transcriptions) from\\s*$'))]")
			if nodes:
				messages.append(LintMessage("t-072", "[text]various sources[/] link not preceded by [text]from[/].", se.MESSAGE_TYPE_ERROR, filename, LintSubmessage.from_nodes(nodes)))

		# In this xpath, we select the 2nd node following `<br/>`, because the node following `<br/>` is white space.
		nodes = dom.xpath("/html/body//p[./text()[re:test(., '\\bby$') and following-sibling::*[1][name() = 'br' and following-sibling::node()[2][name() != 'a' and name() != 'b']]]]")
		if nodes:
			messages.append(LintMessage("s-106", "Proper name in the colophon without parent [xhtml]<a href=\"...\">[/] or [xhtml]<b epub:type=\"z3998:given-name\">[/], or [xhtml]<b>[/] if anonymous.", se.MESSAGE_TYPE_ERROR, filename, LintSubmessage.from_nodes(nodes)))

		nodes = dom.xpath("/html/body//p/b[not(@epub:type) and text() != 'An Unknown Artist' and text() != 'An Anonymous Volunteer' and text() != 'An Anonymous Sponsor']")
		if nodes:
			messages.append(LintMessage("s-107", "Anonymous contributors in the colophon must be exactly [xhtml]<b>An Anonymous Volunteer</b>[/] or [xhtml]<b>An Unknown Artist</b>[/] or [xhtml]<b>An Anonymous Sponsor</b>[/]. [hint]Hint: Is there a missing [attr]@epub:type[/] semantic?[/hint]", se.MESSAGE_TYPE_ERROR, filename, LintSubmessage.from_nodes(nodes)))

	# If we're in the imprint, are the sources represented correctly?
	# We don't have a standard yet for more than two sources (transcription and scan) so just ignore that case for now.
	elif self.is_se_ebook and special_file == "imprint":
		# Check for wrong grammar filled in from template.
		nodes = dom.xpath("/html/body//a[starts-with(@href, 'https://books.google.com/') or starts-with(@href, 'https://www.google.com/books/')][(preceding-sibling::node()[1])[re:test(., 'the\\s+$')]]")
		if nodes:
			messages.append(LintMessage("s-016", "Incorrect [text]the[/] before Google Books link.", se.MESSAGE_TYPE_ERROR, filename, [LintSubmessage("the " + node.to_string(), node.sourceline) for node in nodes]))

		# Check if we forgot to fill any variable slots.
		missing_imprint_vars = [match for var in SE_VARIABLES if (match := source_file.search(fr"\b{var}\b")) is not None]
		if missing_imprint_vars:
			messages.append(LintMessage("m-036", "Variable not replaced with value.", se.MESSAGE_TYPE_ERROR, filename, LintSubmessage.from_matches(missing_imprint_vars)))

		if ebook_flags["has_multiple_transcriptions"] and not dom.xpath("/html/body//a[contains(@href, '#transcriptions')]"):
			messages.append(LintMessage("m-074", "Multiple transcriptions found in metadata, but no link to [text]EBOOK_URL#transcriptions[/].", se.MESSAGE_TYPE_ERROR, filename))

		if ebook_flags["has_multiple_page_scans"] and not dom.xpath("/html/body//a[contains(@href, '#page-scans')]"):
			messages.append(LintMessage("m-075", "Multiple page scans found in metadata, but no link to [text]EBOOK_URL#page-scans[/].", se.MESSAGE_TYPE_ERROR, filename))

		# Check that the formula changed from the default if we added `various sources`.
		if ebook_flags["has_multiple_transcriptions"] or ebook_flags["has_multiple_page_scans"]:
			nodes = dom.xpath("/html/body//a[text() = 'various sources' and not(re:test(preceding-sibling::node()[1], '(digital scans|transcriptions) from\\s*$'))]")
			if nodes:
				messages.append(LintMessage("t-072", "[text]various sources[/] link not preceded by [text]from[/].", se.MESSAGE_TYPE_ERROR, filename))

		# Check for correctly named links. We can't merge this with the colophon check because the colophon breaks `the` with `<br/>`.
		if not ebook_flags["has_multiple_transcriptions"] and not ebook_flags["has_other_sources"]:
			for link in source_links:
				if "gutenberg.org" in link and f"<a href=\"{link}\">Project Gutenberg</a>" not in source_file.contents:
					missing_source_links.append(f"<a href=\"{link}\">Project Gutenberg</a>")

		if not ebook_flags["has_multiple_page_scans"] and not ebook_flags["has_other_sources"]:
			for link in source_links:
				if "hathitrust.org" in link and f"the <a href=\"{link}\">HathiTrust Digital Library</a>" not in source_file.contents:
					missing_source_links.append(f"<a href=\"{link}\">HathiTrust Digital Library</a>")

				if "archive.org" in link and f"the <a href=\"{link}\">Internet Archive</a>" not in source_file.contents:
					missing_source_links.append(f"<a href=\"{link}\">Internet Archive</a>")

				if ("books.google.com" in link or "www.google.com/books/" in link) and f"<a href=\"{link}\">Google Books</a>" not in source_file.contents:
					missing_source_links.append(f"<a href=\"{link}\">Google Books</a>")

		if missing_source_links:
			messages.append(LintMessage("m-037", "Expected transcription/page scan source link not found.", se.MESSAGE_TYPE_ERROR, filename, [LintSubmessage(f"Expected: {text}") for text in missing_source_links]))

	# Endnote checks.
	elif special_file == "endnotes":
		# Do we have to replace `Ibid.`? Only match `Ibid.` if the endnote doesn't appear to cite any names.
		nodes = dom.xpath("/html/body//section[re:test(@epub:type, '\\bendnotes\\b')]/ol/li//abbr[re:test(., '\\b[Ii]bid\\b') and not(ancestor::li[1]//*[contains(@epub:type, 'se:name')])]")
		if nodes:
			messages.append(LintMessage("s-039", "[text]Ibid[/] in endnotes. [hint]Hint: “Ibid” means “The previous reference” which is meaningless with popup endnotes, and must be replaced by the actual thing [text]Ibid[/] refers to, unless it refers to text within the same endnote.[/hint]", se.MESSAGE_TYPE_WARNING, filename, LintSubmessage.from_nodes(nodes)))

		# Check that endnotes have their backlink in the last `<p>` element child of the `<li>`. This also highlights backlinks that are totally missing.
		nodes = dom.xpath("/html/body//section[re:test(@epub:type, '\\bendnotes\\b')]/ol/li[./p[last()][not(a[contains(@epub:type, 'backlink')])] or not(./p[last()])]")
		if nodes:
			messages.append(LintMessage("s-056", "Last [xhtml]<p>[/] child of endnote missing backlink.", se.MESSAGE_TYPE_ERROR, filename, LintSubmessage.from_node_tags(nodes)))

		# Make sure the backlink points to the same note number as the parent endnote ID.
		nodes = dom.xpath("/html/body//section[re:test(@epub:type, '\\bendnotes\\b')]/ol/li//a[contains(@epub:type, 'backlink')][not(re:match(@href, '\\-[0-9]+$')=re:match(ancestor::li/@id, '\\-[0-9]+$'))]")
		if nodes:
			messages.append(LintMessage("s-057", "Backlink noteref fragment identifier doesn’t match endnote number.", se.MESSAGE_TYPE_ERROR, filename, LintSubmessage.from_node_tags(nodes)))

		# Check that citations at the end of endnotes are in a `<cite>` element. If not typogrify will run the last space together with the em dash.
		# This tries to catch that, but limits the match to 20 characterss so that we don't accidentally match a whole sentence that happens to be at the end of an endnote.
		nodes = dom.xpath(f"/html/body//section[re:test(@epub:type, '\\bendnotes\\b')]/ol/li/p[last()][re:test(., '\\.”?{se.WORD_JOINER}?—[A-Z].{{0,20}}\\s*↩$')]")
		if nodes:
			messages.append(LintMessage("s-064", "Endnote citation not wrapped in [xhtml]<cite>[/]. [hint]Hint: Em dashes go within [xhtml]<cite>[/] and it are preceded by exactly one space.[/hint]", se.MESSAGE_TYPE_WARNING, filename, LintSubmessage.from_nodes(nodes)))

		# Match backlink elements whose preceding node doesn't end with ` `, and is also not all whitespace.
		nodes = dom.xpath("/html/body//a[@epub:type='backlink'][(preceding-sibling::node()[1])[not(re:test(., ' $')) and not(normalize-space(.)='')]]")
		if nodes:
			messages.append(LintMessage("t-027", "Endnote backlink not preceded by exactly one space.", se.MESSAGE_TYPE_WARNING, filename, LintSubmessage.from_nodes(nodes)))

	# Check LoI descriptions to see if they match associated `<figcaption>s`.
	elif special_file == "loi":
		mismatched_loi_nodes: list[EasyXmlElement] = []

		for node in dom.xpath("/html/body/nav[contains(@epub:type, 'loi')]//li//a"):
			figure_ref = node.get_attr("href").split("#")[1]
			chapter_ref = regex.findall(r"(.*?)#.*", node.get_attr("href"))[0]
			loi_text = node.inner_text()
			file_dom = self.get_dom(se.abspath_relative_to(Path(chapter_ref), filename))

			try:
				figure = file_dom.xpath(f"//*[@id={se.easy_xml.escape_xpath(figure_ref)}]")[0]
			except Exception:
				# Figure ref not in epub; this is an `epubcheck`-level error, not a `lint`-level error, so just continue.
				continue

			loi_text_matches_figure = False
			# Use `.//img` instead of `./img` because sometimes images can be children of something like `<p>` in a `<figure>`.
			for child in figure.xpath(".//img|./figcaption"):
				figure_text = ""
				loi_text_to_compare = loi_text
				if child.tag == "img":
					figure_text = child.get_attr("alt")
					# Replace/remove characters that don't appear in `@alt` attributes.
					loi_text_to_compare = loi_text_to_compare.replace(se.NO_BREAK_SPACE, ' ').replace(se.WORD_JOINER, '')
				elif child.tag == "figcaption":
					# Remove endnotes.
					child_copy = deepcopy(child)
					for noteref_node in child_copy.xpath("//a[contains(@epub:type, 'noteref')]"):
						noteref_node.remove()

					# Replace tabs and newlines with a single space to better match figcaptions that contain `<br/>`.
					figure_text = regex.sub(r"[ \n\t]+", " ", child_copy.inner_text())

				# Don't create a lint error if the figure text 20 chars or more longer than the LoI text. Sometimes the alt text is very long and descriptive, and the LoI text is truncated on purpose.
				if (len(figure_text) - len(loi_text_to_compare) >= 20) or loi_text_to_compare == figure_text:
					loi_text_matches_figure = True
					break

			if not loi_text_matches_figure:
				mismatched_loi_nodes.append(node)

		if mismatched_loi_nodes:
			messages.append(LintMessage("s-041", "LoI entry text doesn’t match either the referenced element’s [xhtml]<figcaption>[/] element or its [xhtml]<img>[/] [attr]@alt[/] attribute.", se.MESSAGE_TYPE_WARNING, filename, LintSubmessage.from_nodes(mismatched_loi_nodes)))

	return messages

def _lint_xhtml_css_checks(source_file: SourceFile, dom: EasyXmlTree) -> list[LintMessage]:
	"""
	Process CSS checks on an `.xhtml` file.

	INPUTS
	source_file: The source file being checked.
	dom: The DOM of the file being checked.
	stylesheets: The CSS stylesheets applied to the DOM and their cache keys.

	OUTPUTS
	A list of `LintMessage` objects.
	"""

	messages: list[LintMessage] = []
	filename = source_file.filename

	# Do we have any elements that have specified border color?
	# `transparent` and `none` are allowed values for `border-color`.
	nodes = dom.xpath("/html/body//*[attribute::*[re:test(local-name(), '^data-css-border.*?-color$') and not(re:test(., '^transparent|none$'))]]")
	if nodes:
		messages.append(LintMessage("c-004", "Illegal [css-property]border-color[/] specified on element.", se.MESSAGE_TYPE_ERROR, filename, LintSubmessage.from_node_tags(nodes)))

	# Check that `<footer>`s have the expected styling.
	# `<footer>`s may sometimes be aligned with `text-align: center` as well as `text-align: right`.
	# We also ignore ``text-align` on any `<footer>`s whose only child is a postscript, which is typically left-aligned.
	nodes = dom.xpath("/html/body//footer[not(@data-css-margin-top='1em') or (not(@data-css-text-align) and not(./*[contains(@epub:type, 'z3998:postscript') and not(following-sibling::*) and not(preceding-sibling::*) ]))]")
	if nodes:
		messages.append(LintMessage("c-010", "[xhtml]<footer>[/] missing [css]margin-top: 1em; text-align: VALUE;[/]. [hint]Hint: [css-property]text-align[/] is usually set to [val]right[/].[/hint]", se.MESSAGE_TYPE_WARNING, filename, LintSubmessage.from_nodes(nodes)))

	# Check for elements that have `text-align: center` but also `text-indent: 1em`.
	nodes = dom.xpath("/html/body//*[@data-css-text-align='center' and @data-css-text-indent='1em']")
	if nodes:
		messages.append(LintMessage("c-011", "Element with [css]text-align: center;[/] but [css-property]text-indent[/] is [val]1em[/].", se.MESSAGE_TYPE_ERROR, filename, LintSubmessage.from_nodes(nodes)))

	# Check for sections that don't have heading elements, and that do not have `margin-top: 8em`.
	# This tries to find the first `<section>` or `<article>` whose first child is `<p>`, and that doesn't have any ancestor `<section>`s or `<articles>`s with heading content, and that doesn't have the correct top margin.
	# Ignore the titlepage, LoI, and dedications as they typically have unique styling.
	nodes = dom.xpath("/html/body//*[name()='section' or name()='article'][1][./p[1][not(preceding-sibling::*)] and not(re:test(@epub:type, '(titlepage|loi|dedication)')) and not(ancestor::*/*[re:test(name(), '^(h[1-6]|header|hgroup)$')]) and not(@data-css-margin-top='20vh')]")
	if nodes:
		messages.append(LintMessage("c-012", "Sectioning element without heading content, and without [css]margin-top: 20vh;[/].", se.MESSAGE_TYPE_ERROR, filename, LintSubmessage.from_node_tags(nodes)))

	# Check for padding and margin not in `.5` increments, except for table headers/cells which usually need `.25em` increments, and `<hgroup>` including `<h#>` followed by `<p>`, which have special margins set in `core.css`.
	nodes = dom.xpath("/html/body//*[not(re:test(name(), '^(h[1-6]|td|th|hgroup)$')) and not(parent::hgroup and not(following-sibling::*))][attribute::*[re:test(local-name(), 'data-css-(margin|padding)')][re:test(., '^[0-9]*\\.[^5]')]]")
	if nodes:
		messages.append(LintMessage("c-013", "Element with margin or padding not in increments of [val].5em[/].", se.MESSAGE_TYPE_WARNING, filename, LintSubmessage.from_nodes(nodes)))

	# Check for `<table>` without set margins. We ignore tables that are for drama structuring, and tables that are ancestors of `<blockquote>`, because `<blockquote>` has its own margin.
	# We also ignore tables whose preceding sibling sets a bottom margin that is not `0`.
	nodes = dom.xpath("/html/body//table[not(./ancestor-or-self::*[contains(@epub:type, 'z3998:drama')]) and not(./ancestor::blockquote) and not(./preceding-sibling::*[1][@data-css-margin-bottom != '0']) and (not(@data-css-margin-top) or not(@data-css-margin-right) or not(@data-css-margin-bottom) or not(@data-css-margin-left))]")
	if nodes:
		messages.append(LintMessage("c-014", "[xhtml]<table>[/] element without explicit margins. [hint]Hint: Most tables need [css]margin: 1em;[/] or [css]margin: 1em auto 1em auto;[/].[/hint]", se.MESSAGE_TYPE_WARNING, filename, LintSubmessage.from_nodes(nodes)))

	# Check for elements that follow salutations, but that don't have `text-indent: 0`.
	# We have to check both `<p>` elements that are salutations, and also `<p>` elements that have a first child inline element that is a salutation, and that doesn't have following siblings that are senders/valedictions, as that might indicate a letter in a prose context.
	nodes = dom.xpath("/html/body//*[(contains(@epub:type, 'z3998:salutation') or ./preceding-sibling::*[1][contains(@epub:type, 'z3998:salutation') or (name() != 'blockquote' and count(./node()[normalize-space(.)]) = 1 and ./*[contains(@epub:type, 'z3998:salutation')])] or ./*[1][contains(@epub:type, 'z3998:salutation') and not((./following-sibling::node()[1][self::text()]))]) and @data-css-text-indent != '0']")
	if nodes:
		messages.append(LintMessage("c-015", "Element after or containing [val]z3998:salutation[/] semantic doesn’t have [css]text-indent: 0;[/].", se.MESSAGE_TYPE_WARNING, filename, LintSubmessage.from_nodes(nodes)))

	# Check for block-level postscripts that don't have margin-top: 1em. Exclude postscripts that are the first child of blockquote or footer, since blockquotes/footers gives the desired margin.
	nodes = dom.xpath("/html/body//*[(name() = 'div' or name() = 'p') and contains(@epub:type, 'z3998:postscript') and not((./parent::blockquote or ./parent::footer) and count(./preceding-sibling::*) = 0) and @data-css-margin-top != '1em']")
	if nodes:
		messages.append(LintMessage("c-017", "Element with [val]z3998:postscript[/] semantic, but without [css]margin-top: 1em;[/].", se.MESSAGE_TYPE_WARNING, filename, LintSubmessage.from_nodes(nodes)))

	# Check for `<p>` postscripts that don't have `text-indent: 0`.
	nodes = dom.xpath("/html/body//p[contains(@epub:type, 'z3998:postscript') and (not(@data-css-text-align) or @data-css-text-align = 'initial' or @data-css-text-align = 'left') and @data-css-text-indent != '0']")
	if nodes:
		messages.append(LintMessage("c-018", "Element with [val]z3998:postscript[/] semantic, but without [css]text-indent: 0;[/].", se.MESSAGE_TYPE_WARNING, filename, LintSubmessage.from_nodes(nodes)))

	# Check for signature semantic without small caps.
	# Ignore signatures that are only capital letters.
	# Exclude signatures in telegrams, which should have `all-small-caps`.
	nodes = dom.xpath("/html/body//*[contains(@epub:type, 'z3998:signature') and not(@data-css-font-variant = 'small-caps') and not(@data-css-font-style = 'italic') and not(re:test(., '^[A-Z\\.\\s]+$')) and not(ancestor-or-self::*[re:test(@class, '\\btelegram\\b')])]")
	if nodes:
		messages.append(LintMessage("c-019", "Element with [val]z3998:signature[/] semantic, but without [css]font-variant: small-caps;[/] or [css]font-style: italic;[/].", se.MESSAGE_TYPE_ERROR, filename, LintSubmessage.from_nodes(nodes)))

	# Check for `<article>`s or `<section>`s that occur more than once in a file, without page break CSS.
	# Exclude the last element because we don't care if it breaks after the last one.
	nodes = dom.xpath("/html/body[count(./article) > 1 or count(./section) > 1]/*[(name() = 'article' or name() = 'section') and (not(@data-css-break-after) or @data-css-break-after != 'page') and not(position() = last())]")
	if nodes:
		messages.append(LintMessage("c-020", "Multiple [xhtml]<article>[/]s or [xhtml]<section>[/]s in file, but missing [css]break-after: page;[/].", se.MESSAGE_TYPE_WARNING, filename, LintSubmessage.from_node_tags(nodes)))

	# Check for elements that are set in italics, and whose italic children don't have `font-style: normal`.
	nodes = dom.xpath("/html/body//*[@data-css-font-style='italic' and ./*[(name()='i' or name()='em') and @data-css-font-style='italic']]")
	if nodes:
		messages.append(LintMessage("c-021", "Element with [css]font-style: italic;[/], but child [xhtml]<i>[/] or [xhtml]<em>[/] doesn’t have [css]font-style: normal;[/]. [hint]Hint: Italics within italics are typically set in Roman for contrast; if that’s not the case here, can [xhtml]<i>[/] be removed while still preserving italics and semantic inflection?[/hint]", se.MESSAGE_TYPE_WARNING, filename, LintSubmessage.from_nodes(nodes)))

	# Check for tables that appear to be summing/listing numbers, but that are missing `font-variant-numeric` styling.
	nodes = dom.xpath("/html/body//table[count(.//td[not(following-sibling::*) and re:test(., '^[0-9]+$') and not(@data-css-font-variant-numeric='tabular-nums')]) >= 2]")
	if nodes:
		messages.append(LintMessage("c-026", "Table that appears to be listing numbers, but without [css]font-variant-numeric: tabular-nums;[/].", se.MESSAGE_TYPE_WARNING, filename, LintSubmessage.from_node_tags(nodes)))

	return messages

def _lint_xhtml_metadata_checks(self: 'SeEpub', filename: Path, dom: EasyXmlTree) -> list[LintMessage]:
	"""
	Process metadata checks on an `.xhtml` file.

	INPUTS
	filename: The name of the file being checked.
	dom: The DOM of the file being checked.
	self

	OUTPUTS
	A list of `LintMessage` objects.
	"""

	messages: list[LintMessage] = []

	# Check for missing MARC relators.
	# Don't check the landmarks as that may introduce duplicate errors.
	# Only check for top-level elements, to avoid intros in short stories or poems in compilation.
	if not dom.xpath("/html/body//nav[contains(@epub:type, 'landmarks')]"):
		if dom.xpath("/html/body/*[contains(@epub:type, 'introduction') and not(@data-parent)]") and not self.metadata_dom.xpath("/package/metadata/meta[(@property='role') and text()='win']"):
			messages.append(LintMessage("m-030", "[val]introduction[/] semantic inflection found, but no MARC relator [val]win[/] (Writer of introduction).", se.MESSAGE_TYPE_WARNING, filename))

		if dom.xpath("/html/body/*[contains(@epub:type, 'preface') and not(@data-parent)]") and not self.metadata_dom.xpath("/package/metadata/meta[(@property='role') and text()='wpr']"):
			messages.append(LintMessage("m-031", "[val]preface[/] semantic inflection found, but no MARC relator [val]wpr[/] (Writer of preface).", se.MESSAGE_TYPE_WARNING, filename))

		if dom.xpath("/html/body/*[contains(@epub:type, 'afterword') and not(@data-parent)]") and not self.metadata_dom.xpath("/package/metadata/meta[(@property='role') and text()='waw']"):
			messages.append(LintMessage("m-032", "[val]afterword[/] semantic inflection found, but no MARC relator [val]waw[/] (Writer of afterword).", se.MESSAGE_TYPE_WARNING, filename))

		if dom.xpath("/html/body/*[contains(@epub:type, 'foreword') and not(@data-parent)]") and not self.metadata_dom.xpath("/package/metadata/meta[(@property='role') and text()='wfw']"):
			messages.append(LintMessage("m-086", "[val]foreword[/] semantic inflection found, but no MARC relator [val]wfw[/] (Writer of foreword).", se.MESSAGE_TYPE_WARNING, filename))

		if dom.xpath("/html/body/section[re:test(@epub:type, '\\bendnotes\\b') and not(@data-parent)]") and not self.metadata_dom.xpath("/package/metadata/meta[(@property='role') and text()='ann']"):
			messages.append(LintMessage("m-033", "[val]endnotes[/] semantic inflection found, but no MARC relator [val]ann[/] (Annotator).", se.MESSAGE_TYPE_WARNING, filename))

		if dom.xpath("/html/body/*[contains(@epub:type, 'loi') and not(@data-parent)]") and not self.metadata_dom.xpath("/package/metadata/meta[(@property='role') and (text()='ill' or text()='pht')]"):
			messages.append(LintMessage("m-034", "[val]loi[/] semantic inflection found, but no MARC relator [val]ill[/] (Illustrator) or [val]pht[/] (Photographer).", se.MESSAGE_TYPE_WARNING, filename))

		if dom.xpath("/html/body/*[contains(@epub:type, 'dedication') and not(@data-parent)]") and not self.metadata_dom.xpath("/package/metadata/meta[(@property='role') and text()='dto']"):
			messages.append(LintMessage("m-090", "[val]dedication[/] semantic inflection found, but no MARC relator [val]dto[/] (Dedicator).", se.MESSAGE_TYPE_WARNING, filename))

	# Check that `Internet Archive` and `HathiTrust` are preceded by `the`. They might have an immediate preceding text node that ends in `the`, or they might be preceded by a white space node, then a `<br/>`, then a text node ending in `the`.
	nodes = dom.xpath("/html/body//a[(re:test(text(), '[Hh]athi') and re:test(@href, '^https://[^\"]*?hathitrust\\.org')) or (re:test(text(), 'Internet Archive') and re:test(@href, 'https://[^\"]*?archive\\.org'))][(preceding-sibling::node()[2][not(self::br)] and preceding-sibling::node()[1][not(re:test(., '\\sthe $'))]) or (preceding-sibling::node()[2][self::br] and preceding-sibling::node()[3][not(re:test(., '\\sthe$'))]) ]")
	if nodes:
		messages.append(LintMessage("m-061", "Link must be preceded by [text]the[/].", se.MESSAGE_TYPE_ERROR, filename, LintSubmessage.from_nodes(nodes)))

	return messages

def _lint_xhtml_syntax_checks(self: 'SeEpub', source_file: SourceFile, dom: EasyXmlTree, ebook_flags: dict[str, bool], language: str, section_tree: list[EbookSection]) -> list[LintMessage]:
	"""
	Process syntax checks on an `.xhtml` file.

	INPUTS
	source_file: The source file being checked.
	dom: The DOM of the file being checked.
	ebook_flags: A dictionary containing several flags about an ebook.
	language: The language identified in the metadata.

	OUTPUTS
	A list of LintMessage objects
	"""

	messages: list[LintMessage] = []
	filename = source_file.filename
	nodes: list[EasyXmlElement]

	# This block is useful for pretty-printing section_tree should we need to debug it in the future.
	# def dump(item, char):
	#	print(f"{char} {item.section_id} ({item.depth}) {item.has_header}")
	#	for child in item.children:
	#		dump(child, f"	{char}")
	# for section in section_tree:
	#	dump(section, "")
	# exit()

	# Check for numeric entities.
	matches = source_file.findall(r"&#[0-9]+?;")
	if matches:
		messages.append(LintMessage("s-001", "Illegal numeric entity.", se.MESSAGE_TYPE_ERROR, filename, LintSubmessage.from_matches(matches)))

	# Check nested `<blockquote>` elements, but only if it's the first child of another `<blockquote>`.
	nodes = dom.xpath("/html/body//blockquote/*[1][name()='blockquote']")
	if nodes:
		submessages = [LintSubmessage(node.to_string()[:100], node.sourceline) for node in nodes]
		messages.append(LintMessage("s-005", "Nested [xhtml]<blockquote>[/] element.", se.MESSAGE_TYPE_WARNING, filename, submessages))

	# Check to see if we've marked something as poetry or verse, but didn't include a first `<span>`.
	# This xpath selects the `<p>` elements, whose parents are poem/verse, and whose first child is not a `<span>`.
	nodes = dom.xpath("/html/body//*[re:test(@epub:type, 'z3998:(poem|verse|song|hymn|lyrics)')]/p[not(./*[name()='span' and position()=1])]")
	if nodes:
		submessages: list[LintSubmessage] = []
		for node in nodes:
			# Get the first line of the poem, if it's a text node, so that we can include it in the error messages.
			# If it's not a text node then just ignore it and add the error anyway.
			submessage = LintSubmessage("", node.sourceline)
			try:
				match = node.xpath("./descendant-or-self::text()[normalize-space(.)]", str)[0].strip()
				if match: # Make sure we don't append an empty string.
					submessage.text = match
			except IndexError:
				pass

			submessages.append(submessage)

		messages.append(LintMessage("s-006", "Poem or verse [xhtml]<p>[/] (stanza) without [xhtml]<span>[/] (line) element.", se.MESSAGE_TYPE_WARNING, filename, submessages))

	# Check for elements that don't have a direct block child.
	# Allow white space and comments before the first child.
	# Ignore children of the ToC and landmarks as they do not require `<p>` children.
	nodes = dom.xpath("/html/body//*[(name()='blockquote' or name()='dd' or name()='header' or name()='li' or name()='footer') and not(./ancestor::*[contains(@epub:type, 'toc') or contains(@epub:type, 'landmarks')]) and (node()[normalize-space(.) and not(self::comment())])[1][not(name()='p' or name()='blockquote' or name()='div' or name()='table' or name()='header' or name()='ul' or name()='ol' or name() = 'section' or name()='footer' or name()='hgroup' or re:test(name(), '^h[0-6]'))]]")
	if nodes:
		messages.append(LintMessage("s-007", "Element requires at least one block-level child.", se.MESSAGE_TYPE_WARNING, filename, LintSubmessage.from_nodes(nodes)))

	# Check for block-level tags that end with `<br/>`.
	nodes = dom.xpath("/html/body//*[self::p or self::blockquote or self::table or self::ol or self::ul or self::section or self::article][br[last()][not(following-sibling::text()[normalize-space()])][not(following-sibling::*)]]")
	if nodes:
		messages.append(LintMessage("s-008", "[xhtml]<br/>[/] element found before closing tag of block-level element.", se.MESSAGE_TYPE_ERROR, filename, LintSubmessage.from_node_tags(nodes)))

	# Check for `<hgroup>` elements with only one child.
	nodes = dom.xpath("/html/body//hgroup[count(*)=1]")
	if nodes:
		messages.append(LintMessage("s-009", "[xhtml]<hgroup>[/] element with only one child.", se.MESSAGE_TYPE_ERROR, filename, LintSubmessage.from_nodes(nodes)))

	# Check for empty elements. Elements are empty if they have no children and no non-whitespace text.
	# Use `name()` to check for MathML elements, because if the MathML namespace is not declared in a given file and we search by the `m:` namespace then this xpath will fail entirely.
	nodes = dom.xpath("/html/body//*[not(self::br) and not(self::hr) and not(self::img) and not(self::td) and not(self::th) and not(self::link) and not(self::col) and not(self::colgroup) and not(local-name()='none') and not(local-name()='mspace') and not(local-name()='mprescripts')][not(./*)][not(normalize-space())][not(./ancestor::*[local-name()='annotation-xml'])]")
	if nodes:
		messages.append(LintMessage("s-010", "Empty element. [hint]Hint: Use [xhtml]<hr/>[/] for thematic breaks if appropriate.[/hint]", se.MESSAGE_TYPE_ERROR, filename, LintSubmessage.from_nodes(nodes)))

	# Check for `<section>` and `<article>` without `id` attribute.
	# Ignore items within `<blockquote>` as that is a new sectioning root and we don't need to address sectioning elements in quotations.
	nodes = dom.xpath("/html/body//*[self::section or self::article][not(@id)][not(ancestor::blockquote)]")
	if nodes:
		messages.append(LintMessage("s-011", "Element without [attr]@id[/] attribute.", se.MESSAGE_TYPE_ERROR, filename, LintSubmessage.from_node_tags(nodes)))

	# Check for `<pre>` elements.
	nodes = dom.xpath("/html/body//pre")
	if nodes:
		messages.append(LintMessage("s-013", "Illegal [xhtml]<pre>[/] element.", se.MESSAGE_TYPE_ERROR, filename, LintSubmessage.from_nodes(nodes)))

	# Check for `<br/>` after block-level elements.
	nodes = dom.xpath("/html/body//*[self::p or self::blockquote or self::table or self::ol or self::ul or self::section or self::article][following-sibling::br]")
	if nodes:
		messages.append(LintMessage("s-014", "[xhtml]<br/>[/] after block-level element.", se.MESSAGE_TYPE_ERROR, filename, LintSubmessage.from_node_tags(nodes)))

	# Check for `<hr>` elements before the end of a section, which is a common PG artifact.
	nodes = dom.xpath("/html/body//hr[count(following-sibling::*)=0]")
	if nodes:
		messages.append(LintMessage("s-012", "Illegal [xhtml]<hr/>[/] as last child.", se.MESSAGE_TYPE_ERROR, filename, LintSubmessage.from_node_tags(nodes)))

	# Check for `<hgroup>` elements with a subtitle but no title.
	nodes = dom.xpath("/html/body//hgroup[./*[contains(@epub:type, 'subtitle')] and not(./*[contains(concat(' ', @epub:type, ' '), ' title ')])]")
	if nodes:
		messages.append(LintMessage("s-015", "Element has [val]subtitle[/] semantic, but without a sibling having a [val]title[/] semantic.", se.MESSAGE_TYPE_ERROR, filename, LintSubmessage.from_nodes(nodes)))

	# Check for deprecated MathML elements.
	# Note we dont select directly on element name, because we want to ignore any namespaces that may (or may not) be defined.
	nodes = dom.xpath("/html/body//*[local-name()='mfenced']")
	if nodes:
		messages.append(LintMessage("s-017", "Illegal [xhtml]<m:mfenced>[/]. [hint]Hint: Use [xhtml]<m:mrow><m:mo fence=\"true\">(</m:mo>...<m:mo fence=\"true\">)</m:mo></m:mrow>[/].[/hint]", se.MESSAGE_TYPE_ERROR, filename, LintSubmessage.from_node_tags(nodes)))

	# Check for `<figure>` elements without `id` attributes.
	nodes = dom.xpath("/html/body//img[@id]")
	if nodes:
		messages.append(LintMessage("s-018", "[xhtml]<img>[/] element with [attr]@id[/] attribute. [hint]Hint: [attr]@id[/] attributes go on parent [xhtml]<figure>[/] elements. Images that are inline (i.e. that do not have a parent [xhtml]<figure>[/]) do not have [attr]@id[/] attributes.[/hint]", se.MESSAGE_TYPE_ERROR, filename, LintSubmessage.from_node_tags(nodes)))

	# Check for `id` attributes on `<h#>` elements, but allow them if used by an `aria-labelledby` attribute elsewhere in the document.
	nodes = dom.xpath("/html/body//*[re:test(name(), '^h[1-6]$') and @id and not(//*/@aria-labelledby=@id)]")
	if nodes:
		messages.append(LintMessage("s-019", "[xhtml]<h#>[/] element with [attr]@id[/] attribute. [hint]Hint: [xhtml]<h#>[/] elements should be wrapped in [xhtml]<section>[/] elements, which should hold the [attr]@id[/] attribute.[/hint]", se.MESSAGE_TYPE_WARNING, filename, LintSubmessage.from_node_tags(nodes)))

	# Check for legal cases that aren't italicized.
	# We can't use this because `v.` appears as short for `volume`, and we may also have sporting events without italics.
	#nodes = dom.xpath("/html/body//abbr[text()='v.' or text()='versus'][not(parent::i)]")
	#if nodes:
	#	messages.append(LintMessage("t-xxx", "Legal case without parent [xhtml]<i>[/].", se.MESSAGE_TYPE_WARNING, filename, {f"{node.to_string()}." for node in nodes}))

	# Only do this check if there's one `<h#>` or one `<hgroup>` elements. If there's more than one, then the XHTML file probably requires an overarching title.
	# We merge two xpaths here because `<h#>`/`<hgroup>` can be either a direct child of `<section>`, or it could be nested in `<header>`.
	if len(dom.xpath("/html/body/*[name()='section' or name()='article']/*[re:test(name(), '^h[1-6]$') or name()='hgroup'] | /html/body/*[name()='section' or name()='article']/header/*[re:test(name(), '^h[1-6]$') or name()='hgroup']"))==1:
		title = se.formatting.generate_title(dom)

		unexpected_titles: list[LintSubmessage] = []
		for node in dom.xpath(f"/html/head/title[text()!={se.easy_xml.escape_xpath(title.replace("&amp;", "&"))}]"):
			unexpected_titles.append(LintSubmessage(f"Found: {node.text}\nExpected: {title}", node.sourceline))

		if unexpected_titles:
			messages.append(LintMessage("s-021", "Unexpected value for [xhtml]<title>[/] element. [hint]Hint: Beware hidden Unicode characters![/hint]", se.MESSAGE_TYPE_ERROR, filename, unexpected_titles))

	# Check to see if `<h#>` elements are correctly titlecased.
	# Ignore `<h#>` elements with an `xml:lang` attribute, as other languages have different titlecasing rules.
	incorrectly_titlecased_titles: list[LintSubmessage] = []
	nodes = dom.xpath("/html/body//*[re:test(name(), '^h[1-6]$') or (name() = 'p' and parent::hgroup)][not(contains(@epub:type, 'z3998:roman')) and not(@xml:lang)]")
	for node in nodes:
		node_copy = deepcopy(node)

		# Remove *leading* and *ending* Roman `<span>`s.
		# This matches the first child node and last child node, excluding white space nodes, if it contains the `z3998:roman` semantic.
		for element in node_copy.xpath("./node()[normalize-space(.)][1][contains(@epub:type, 'z3998:roman')] | ./node()[normalize-space(.)][last()][contains(@epub:type, 'z3998:roman')]"):
			element.remove()

		# Remove noterefs.
		for element in node_copy.xpath(".//a[contains(@epub:type, 'noteref')]"):
			element.remove()

		# Remove hidden elements, for example in poetry identified by first line (Keats).
		for element in node_copy.xpath(".//*[@hidden]"):
			element.remove()

		# Unwrap (not remove) any subelements in subtitles, as they may trip up further regexes.
		for element in node_copy.xpath(".//*[contains(@epub:type, 'subtitle')]//*"):
			element.unwrap()

		title = node_copy.inner_xml()

		# Remove leading leftover spacing and punctuation.
		title = regex.sub(r"^[\s\.\,\!\?\:\;]*", "", title)

		# Normalize whitespace.
		title = regex.sub(r"\s+", " ", title).strip()

		# Do we have a subtitle? If so the first letter of that must be capitalized, so we pull that out.
		subtitle_matches = regex.findall(r"(.*?)<span epub:type=\"subtitle\">(.*?)</span>(.*?)", title, flags=regex.DOTALL)
		if subtitle_matches:
			for title_header, subtitle, title_footer in subtitle_matches:
				title_header = se.formatting.titlecase(se.formatting.remove_tags(title_header).strip())
				subtitle = se.formatting.titlecase(se.formatting.remove_tags(subtitle).strip())
				title_footer = se.formatting.titlecase(se.formatting.remove_tags(title_footer).strip())

				titlecased_title = f"{title_header} {subtitle} {title_footer}"
				titlecased_title = titlecased_title.strip()

				title = se.formatting.remove_tags(title).strip()
				if title != titlecased_title:
					incorrectly_titlecased_titles.append(LintSubmessage(f"Found: {title}\nExpected: {titlecased_title}", node.sourceline))

		# No subtitle? Much more straightforward.
		else:
			titlecased_title = se.formatting.titlecase(se.formatting.remove_tags(title))
			title = se.formatting.remove_tags(title)
			if title != titlecased_title:
				incorrectly_titlecased_titles.append(LintSubmessage(f"Found: {title}\nExpected: {titlecased_title}", node.sourceline))

	if incorrectly_titlecased_titles:
		messages.append(LintMessage("s-023", "Title not correctly titlecased.", se.MESSAGE_TYPE_WARNING, filename, incorrectly_titlecased_titles))

	# Check for `<header>` elements that are entirely non-English.
	nodes = dom.xpath("/html/body//*[re:test(name(), '^h[1-6]$')][./i[@xml:lang][count(preceding-sibling::node()[normalize-space(.)]) + count(following-sibling::node()[normalize-space(.)])=0]]")
	if nodes:
		messages.append(LintMessage("s-024", "Entirely non-English header set in italics. [hint]Hint: Don’t use italics, and put the [attr]@xml:lang[/] attribute on the [xhtml]<h#>[/] element.[/hint]", se.MESSAGE_TYPE_ERROR, filename, LintSubmessage.from_nodes(nodes)))

	nodes = dom.xpath("//*[re:test(@epub:type, '\\bse:name\\.') and re:test(., '^[“][^”]+”?$|^[^“]+”$|^‘|[\\.,;]$') and not(name()='abbr' or .//abbr[position()=last()]) and not(ancestor-or-self::section[contains(@epub:type, 'colophon')])]")
	if nodes:
		messages.append(LintMessage("s-025", "Illegal scare quotes or ending punctuation in title of media. [hint]Hint: surrounding punctuation isn’t a part of a title.[/hint]", se.MESSAGE_TYPE_ERROR, filename, LintSubmessage.from_nodes(nodes)))

	# Check for `z3998:roman elements with invalid values. Roman numerals can occasionally end in `j` as an alias for ending `i`. See _The Worm Ouroboros_.
	# We also allow the numeral to end in a digit, because that might be an endnote. For example `<h2 epub:type="z3998:ordinal z3998:roman">II<a href="..." epub:type="noteref">3</a></h2>`.
	nodes = dom.xpath("/html/body//*[contains(@epub:type, 'z3998:roman') and not(re:test(normalize-space(.), '^[ivxlcdmIVXLCDM]+j?[0-9]*?$'))]")
	if nodes:
		messages.append(LintMessage("s-026", "Invalid Roman numeral.", se.MESSAGE_TYPE_WARNING, filename, LintSubmessage.from_nodes(nodes)))

	# Check for `<h#>` elements that are higher or lower than their expected level based on how deep they are in `<section>`s or `<article>`s. Exclude `<nav>` in the ToC.
	# Get all `<h#>` elements not preceded by other `<h#>` elements (this includes the 1st item of an `<hgroup>` but not the next items).
	# Exclude the ToC and landmarks.
	invalid_headers: list[EasyXmlElement] = []
	invalid_parent_ids: list[EasyXmlElement] = []
	for heading in dom.xpath("/html/body//*[re:test(name(), '^h[1-6]$') and not(./preceding-sibling::*[re:test(name(), '^h[1-6]$')]) and not(./ancestor::*[re:test(@epub:type, '\\b(toc|landmarks)\\b')])]"):
		# Get the IDs of the direct parent section.
		parent_section = heading.xpath("./ancestor::*[@id and re:test(name(), '^(section|article|nav)$')][1]")

		if parent_section:
			section = _find_ebook_section(parent_section[0].get_attr("id"), section_tree)

			if not section:
				# We can accidentally raise `s-029` if the file isn't in the spine. This is technically correct, but `s-029` is a misleading message in that case, and `f-007` will also be raised, which is the correct message.
				if filename in self.spine_file_paths:
					invalid_parent_ids.append(parent_section[0])
			else:
				if str(section.depth) != heading.tag[1:2]:
					invalid_headers.append(heading)

	if invalid_parent_ids:
		messages.append(LintMessage("s-029", "Section with [attr]@data-parent[/] attribute, but no section having that [attr]@id[/] in ebook.", se.MESSAGE_TYPE_ERROR, filename, LintSubmessage.from_node_tags(invalid_parent_ids)))
	if invalid_headers:
		messages.append(LintMessage("s-085", "[xhtml]<h#>[/] element found in a [xhtml]<section>[/] or a [xhtml]<article>[/] at an unexpected level. [hint]Hint: Headings not in the title page start at [xhtml]<h2>[/]. If this work has parts, should this header be [xhtml]<h3>[/] or higher?[/hint]", se.MESSAGE_TYPE_ERROR, filename, LintSubmessage.from_nodes(invalid_headers)))

	# Run some checks on `epub:type` values.
	incorrect_attrs: list[LintSubmessage] = []
	unnecessary_z3998_attrs: list[LintSubmessage] = []
	duplicate_attrs: list[EasyXmlElement] = []

	for node in dom.xpath("//*[@epub:type]"):
		attrs: set[str] = set()

		for val in regex.split(r"\s+", node.get_attr("epub:type")):
			if val in attrs:
				duplicate_attrs.append(node)
			else:
				attrs.add(val)

			if val.startswith("z3998:"):
				bare_val = val.replace("z3998:", "")
				if bare_val not in Z3998_SEMANTIC_VOCABULARY:
					incorrect_attrs.append(LintSubmessage(val, node.sourceline))

				elif bare_val in EPUB_SEMANTIC_VOCABULARY:
					unnecessary_z3998_attrs.append(LintSubmessage(val, node.sourceline))

			elif val.startswith("se:"):
				bare_val = val.replace("se:", "")
				if bare_val not in SE_SEMANTIC_VOCABULARY:
					incorrect_attrs.append(LintSubmessage(val, node.sourceline))

			else:
				# Regular epub vocabulary.
				if val not in EPUB_SEMANTIC_VOCABULARY:
					incorrect_attrs.append(LintSubmessage(val, node.sourceline))

	if duplicate_attrs:
		messages.append(LintMessage("s-031", "Duplicate value in [attr]@epub:type[/] attribute.", se.MESSAGE_TYPE_ERROR, filename, LintSubmessage.from_node_tags(duplicate_attrs)))
	if incorrect_attrs:
		messages.append(LintMessage("s-032", "Invalid value for [attr]@epub:type[/] attribute.", se.MESSAGE_TYPE_ERROR, filename, incorrect_attrs))
	if unnecessary_z3998_attrs:
		messages.append(LintMessage("s-034", "Semantic used from the z3998 vocabulary, but the same semantic exists in the EPUB vocabulary.", se.MESSAGE_TYPE_ERROR, filename, unnecessary_z3998_attrs))

	# Check if language tags in individual files match the language in the metadata file.
	# `loi` is in `IGNORED_FILENAMES`, but should not be excluded from this particular test.
	if filename.name not in IGNORED_FILENAMES or filename.name == "loi.xhtml":
		nodes = dom.xpath("/html[@xml:lang]")
		for node in nodes:
			file_language = node.get_attr("xml:lang")
			if file_language != language:
				messages.append(LintMessage("s-033", "[attr]@xml:lang[/] value on [xhtml]<html>[/] element doesn’t match language set in metadata.", se.MESSAGE_TYPE_WARNING, filename, [LintSubmessage(f"Found: {file_language}\nExpected: {language}", node.sourceline)]))

	nodes = dom.xpath("/html/body//em[re:test(., '(^“[^”]+$|^[^“]+”$|^“.+”$)')]")
	if nodes:
		messages.append(LintMessage("s-030", "[xhtml]<em>[/] outside of quotation marks.", se.MESSAGE_TYPE_WARNING, filename, LintSubmessage.from_nodes(nodes)))

	# Check for endnotes.
	nodes = dom.xpath("/html/body//section[re:test(@epub:type, '\\bendnotes\\b')]/ol/li/p[not(preceding-sibling::*)]/cite[not(preceding-sibling::node()[normalize-space(.)]) and (following-sibling::node()[normalize-space(.)])[1][contains(@epub:type, 'backlink')]]")
	if nodes:
		messages.append(LintMessage("s-035", "Endnote containing only [xhtml]<cite>[/].", se.MESSAGE_TYPE_WARNING, filename, LintSubmessage.from_nodes(nodes)))

	# Check for wrong semantics in frontmatter/backmatter.
	nodes = dom.xpath("/html/body/section[not(@data-parent) and re:test(@epub:type, '\\b(dedication|introduction|preface|foreword|preamble|titlepage|halftitlepage|imprint|epigraph|acknowledgements)\\b') and not(ancestor-or-self::*[contains(@epub:type, 'frontmatter')])]")
	if nodes:
		messages.append(LintMessage("s-036", "No [val]frontmatter[/] semantic inflection for what looks like a frontmatter file.", se.MESSAGE_TYPE_WARNING, filename, LintSubmessage.from_node_tags(nodes)))

	nodes = dom.xpath("/html/body/section[not(@data-parent) and re:test(@epub:type, '\\b(endnotes|loi|afterword|appendix|colophon|copyright\\-page|lot)\\b') and not(ancestor-or-self::*[contains(@epub:type, 'backmatter')])]")
	if nodes:
		messages.append(LintMessage("s-037", "No [val]backmatter[/] semantic inflection for what looks like a backmatter file.", se.MESSAGE_TYPE_WARNING, filename, LintSubmessage.from_node_tags(nodes)))

	# Check for leftover asterisms. Asterisms are sequences of any of these chars: `* . • -⁠ —`.
	nodes = dom.xpath("/html/body//*[self::p or self::div][re:test(., '^\\s*[\\*\\.•\\-⁠—]\\s*([\\*\\.•\\-⁠—]\\s*)+$')]")
	if nodes:
		messages.append(LintMessage("s-038", "Illegal asterism. [hint]Hint: Section/scene breaks must be defined by an [xhtml]<hr/>[/] element.[/hint]", se.MESSAGE_TYPE_ERROR, filename, LintSubmessage.from_nodes(nodes)))

	nodes = dom.xpath("/html/body//*[@data-parent = parent::*/@id]")
	if nodes:
		messages.append(LintMessage("s-040", "Element with [attr]@data-parent[/] attribute, but its parent is in the same file.", se.MESSAGE_TYPE_ERROR, filename, LintSubmessage.from_node_tags(nodes)))

	# Check for `<table>` element without a `<tbody>` child.
	nodes = dom.xpath("/html/body//table[not(tbody)]")
	if nodes:
		messages.append(LintMessage("s-042", "[xhtml]<table>[/] element without [xhtml]<tbody>[/] child.", se.MESSAGE_TYPE_ERROR, filename, LintSubmessage.from_node_tags(nodes)))

	# Check that short stories are on an `<article>` element.
	nodes = dom.xpath("/html/body/section[contains(@epub:type, 'se:short-story') or contains(@epub:type, 'se:novella')]")
	if nodes:
		messages.append(LintMessage("s-043", "[val]se:short-story[/] semantic on element that isn’t [xhtml]<article>[/].", se.MESSAGE_TYPE_ERROR, filename, LintSubmessage.from_node_tags(nodes)))

	# Check for poetry/verse without a descendent `<p>` element.
	# Skip the ToC landmarks because it may have poem/verse semantic children.
	nodes = dom.xpath("/html/body//*[re:test(@epub:type, 'z3998:(poem|verse|song|hymn|lyrics)')][not(descendant::p)][not(ancestor::nav[contains(@epub:type, 'landmarks')])]")
	if nodes:
		messages.append(LintMessage("s-044", "Element with poem or verse semantic, without descendant [xhtml]<p>[/] (stanza) element.", se.MESSAGE_TYPE_WARNING, filename, LintSubmessage.from_node_tags(nodes)))

	# Check for `<abbr>` elements that have two or more letters/periods, that don't have a semantic `epub:type`.
	# `SS.` is the French abbreviation for `Saints`.
	nodes = dom.xpath("/html/body//abbr[not(@epub:type)][text() != 'U.S.' and text() != 'SS.'][re:test(., '([A-Z]\\.?){2,}')]")
	filtered_nodes: list[EasyXmlElement] = []
	for node in nodes:
		add_node = True

		if node.text in INITIALISM_EXCEPTIONS:
			add_node = False
		elif node.get_attr("class"):
			for attr_value in node.get_attr("class").split():
				if attr_value in IGNORED_CLASSES:
					add_node = False
					break
		elif node.text in ("A.M.", "P.M.") and node.xpath("count(./preceding-sibling::node()[re:test(., '[0-9]\\s$')])", float)[0] > 0:
			# Ignore instances of capitalized times, usually in titles. For example: `From 10:20 <abbr>P.M.</abbr> to 10:47 <abbr>P.M.</abbr>` in a chapter title.
			# We have to test for a preceding number because `<abbr>P.M.</abbr>` in other contexts may mean `Prime Minister`.
			add_node = False

		if add_node:
			filtered_nodes.append(node)

	if filtered_nodes:
		messages.append(LintMessage("s-045", "[xhtml]<abbr>[/] element without semantic inflection.", se.MESSAGE_TYPE_WARNING, filename, LintSubmessage.from_nodes(filtered_nodes)))

	# Check for `<p>` elements that has some element children, which are only `<span>` and `<br>` children, but the parent doesn't have poem/verse semantics.
	# Ignore `<span>`s that have a `class`, but not if it's an `i#` `class` (for poetry indentation).
	nodes = dom.xpath("/html/body//p[not(./text()[normalize-space(.)])][*][not(ancestor::*[re:test(@epub:type, 'z3998:(poem|verse|song|hymn|lyrics)')])][not(*[not(self::span) and not(self::br)])][ (not(span[@epub:type]) and not(span[@class]) ) or span[re:test(@class, '\\bi[0-9]\\b')]]")
	if nodes:
		messages.append(LintMessage("s-046", "[xhtml]<p>[/] element containing only [xhtml]<span>[/] and [xhtml]<br>[/] elements, but its parent doesn’t have the [val]z3998:poem[/], [val]z3998:verse[/], [val]z3998:song[/], [val]z3998:hymn[/], or [val]z3998:lyrics[/] semantic. [hint]Hint: Multi-line clauses that aren’t verse don’t require [xhtml]<span>[/]s.[/hint]", se.MESSAGE_TYPE_WARNING, filename, LintSubmessage.from_nodes(nodes)))

	# For this series of selections, we select spans that are direct children of `<p>`, because sometimes a line of poetry may have a nested `<span>`.
	nodes = dom.xpath("/html/body/*[re:test(@epub:type, 'z3998:(poem|verse|song|hymn|lyrics)')]/descendant-or-self::*/p/span/following-sibling::*[contains(@epub:type, 'noteref') and name()='a' and position()=1]")
	if nodes:
		messages.append(LintMessage("s-047", "[val]noteref[/] as a direct child of element with poem or verse semantic. [hint]Hint: [val]noteref[/]s should be in their parent [xhtml]<span>[/].[/hint]", se.MESSAGE_TYPE_ERROR, filename, LintSubmessage.from_nodes(nodes)))

	# Check for incorrectly applied `se:name` semantic.
	nodes = dom.xpath("/html/body//*[self::p or self::blockquote][contains(@epub:type, 'se:name.')]")
	if nodes:
		messages.append(LintMessage("s-048", "[val]se:name[/] semantic on block element. [hint]Hint: [val]se:name[/] indicates the contents is the name of something.[/hint]", se.MESSAGE_TYPE_WARNING, filename, LintSubmessage.from_node_tags(nodes)))

	# Check for `<header>` elements with only `<h#>` child elements.
	nodes = dom.xpath("/html/body//header[./*[re:test(name(), 'h[1-6]') and (count(preceding-sibling::*) + count(following-sibling::*)=0)]]")
	if nodes:
		messages.append(LintMessage("s-049", "[xhtml]<header>[/] element whose only child is an [xhtml]<h#>[/] element.", se.MESSAGE_TYPE_ERROR, filename, LintSubmessage.from_nodes(nodes)))

	# Check for `<span>`s that only exist to apply `epub:type`.
	nodes = dom.xpath("/html/body//*[span[@epub:type][count(preceding-sibling::node()[normalize-space(.)]) + count(following-sibling::node()[normalize-space(.)])=0]]")
	if nodes:
		messages.append(LintMessage("s-050", "[xhtml]<span>[/] element appears to exist only to apply [attr]@epub:type[/]. [hint]Hint: [attr]@epub:type[/] should go on the parent element instead, without a [xhtml]<span>[/] element.[/hint]", se.MESSAGE_TYPE_ERROR, filename, LintSubmessage.from_nodes(nodes)))

	# Check for language tags misusing the `unk` lang code.
	nodes = dom.xpath("//*[@xml:lang='unk']")
	if nodes:
		messages.append(LintMessage("s-051", "Illegal [val]unk[/] value for language. [hint]Hint: Did you mean [val]und[/] (undefined)?[/hint]", se.MESSAGE_TYPE_ERROR, filename, LintSubmessage.from_nodes(nodes)))

	# Check for `title` attributes on `<abbr>` elements.
	nodes = dom.xpath("/html/body//abbr[@title]")
	if nodes:
		messages.append(LintMessage("s-052", "[xhtml]<abbr>[/] element with illegal [attr]@title[/] attribute.", se.MESSAGE_TYPE_ERROR, filename, LintSubmessage.from_node_tags(nodes)))

	nodes = dom.xpath("/html/body//blockquote//p[parent::*[name()='footer'] or parent::*[name()='blockquote']]//cite") # Sometimes the `<p>` may be in a `<footer>`.
	if nodes:
		messages.append(LintMessage("s-054", "[xhtml]<cite>[/] as child of [xhtml]<p>[/] in [xhtml]<blockquote>[/]. [hint]Hint: [xhtml]<cite>[/] should be the direct child of [xhtml]<blockquote>[/].[/hint]", se.MESSAGE_TYPE_WARNING, filename, LintSubmessage.from_nodes(nodes)))

	# Check for `<th>` element without a `<thead>` ancestor. However, `<th scope="...">` and `<th/>` are allowed, for use in tables with headers in the middle of tables (https://standardebooks.org/ebooks/dorothy-day/the-eleventh-virgin) and vertical table headers (https://standardebooks.org/ebooks/charles-babbage/passages-from-the-life-of-a-philosopher).
	nodes = dom.xpath("/html/body//table//th[not(ancestor::thead)][not(@scope)][not(count(node())=0)]")
	if nodes:
		messages.append(LintMessage("s-055", "[xhtml]<th>[/] element not in [xhtml]<thead>[/] ancestor. [hint]Hint: [xhtml]<th>[/] elements used as mid-table headings or horizontal row headings require the [attr]@scope[/] attribute.[/hint]", se.MESSAGE_TYPE_ERROR, filename, LintSubmessage.from_node_tags(nodes)))

	# Check for `z3998:stage-direction` on elements that are not `<i>`.
	nodes = dom.xpath("/html/body//*[contains(@epub:type, 'z3998:stage-direction') and name() !='i' and name() !='abbr' and name() !='p']")
	if nodes:
		messages.append(LintMessage("s-058", "Illegal [attr]@z3998:stage-direction[/] semantic. [hint]Hint: [attr]@z3998:stage-direction[/] is only allowed on [xhtml]<i>[/], [xhtml]<abbr>[/], and [xhtml]<p>[/] elements.[/hint]", se.MESSAGE_TYPE_WARNING, filename, LintSubmessage.from_nodes(nodes)))

	# Check that internal links don't begin with `../`.
	nodes = dom.xpath("/html/body//a[re:test(@href, '^\\.\\./text/')]")
	if nodes:
		messages.append(LintMessage("s-059", "Internal link beginning with [val]../text/[/].", se.MESSAGE_TYPE_ERROR, filename, LintSubmessage.from_node_tags(nodes)))

	# Check for italics on things that shouldn't be italics.
	nodes = dom.xpath("/html/body//i[contains(@epub:type, 'se:name.music.song') or contains(@epub:type, 'se:name.publication.short-story') or contains(@epub:type, 'se:name.publication.essay')]")
	if nodes:
		messages.append(LintMessage("s-060", "Italics on name that requires quotes instead.", se.MESSAGE_TYPE_WARNING, filename, LintSubmessage.from_nodes(nodes)))

	# Check for `<h#>` elements followed by header content, that are not children of `<header>`.
	# Only match if there is a following `<p>`, because we could have the case where there's an epigraph after a division title.
	nodes = dom.xpath("/html/body//*[self::h1 or self::h2 or self::h3 or self::h4 or self::h5 or self::h6][following-sibling::*[contains(@epub:type, 'epigraph') or contains(@epub:type, 'se:bridgehead')]][following-sibling::p][not(parent::header)]")
	if nodes:
		messages.append(LintMessage("s-061", "Title and following header content not in a [xhtml]<header>[/] element.", se.MESSAGE_TYPE_ERROR, filename, LintSubmessage.from_nodes(nodes)))

	# Check for `<dt>` elements without exactly one `<dfn>` child, but only in glossaries.
	nodes = dom.xpath("/html/body//*[contains(@epub:type, 'glossary')]//dt[not(count(./dfn)=1)]")
	if nodes:
		messages.append(LintMessage("s-062", "[xhtml]<dt>[/] element in a glossary without exactly one [xhtml]<dfn>[/] child.", se.MESSAGE_TYPE_ERROR, filename, LintSubmessage.from_nodes(nodes)))

	# Check that `z3998:persona` is only on `<b>` or `<td>`. We use the `contact()` xpath function so we don't catch `z3998:personal-name`.
	nodes = dom.xpath("/html/body//*[contains(concat(' ', @epub:type, ' '), ' z3998:persona ') and not(self::b or self::td)]")
	if nodes:
		messages.append(LintMessage("s-063", "[val]z3998:persona[/] semantic on element that isn’t a [xhtml]<b>[/] or [xhtml]<td>[/].", se.MESSAGE_TYPE_ERROR, filename, LintSubmessage.from_nodes(nodes)))

	# Check for `fulltitle` semantic on a header not in the half title.
	nodes = dom.xpath("/html/body//*[contains(@epub:type, 'fulltitle') and name()!='h2' and name()!='hgroup' and not(ancestor::*[contains(@epub:type, 'halftitlepage')])]")
	if nodes:
		messages.append(LintMessage("s-065", "[val]fulltitle[/] semantic on element that isn’t in the half title.", se.MESSAGE_TYPE_ERROR, filename, LintSubmessage.from_nodes(nodes)))

	# Check for header elements that have a label, but are missing the `se:label` semantic.
	# Find `<h#>` elements whose first child is a text node matching a label type, and where that text node's next sibling is a semantic roman numeral.
	nodes = dom.xpath("/html/body//*[re:test(name(), '^h[1-6]$')][./node()[1][self::text() and not(./*) and re:test(normalize-space(.), '^(Part|Book|Volume|Section|Act|Scene)$') and following-sibling::*[1][contains(@epub:type, 'z3998:roman')]]]")
	if nodes:
		messages.append(LintMessage("s-066", "Header element missing [val]se:label[/] semantic.", se.MESSAGE_TYPE_WARNING, filename, LintSubmessage.from_nodes(nodes)))

	# Check for header elements that have a `se:label` semantic, but are missing an `z3998:ordinal` sibling.
	nodes = dom.xpath("/html/body//*[re:test(name(), '^h[1-6]$')][./span[contains(@epub:type, 'se:label')]][not(./span[contains(@epub:type, 'z3998:ordinal')])]")
	if nodes:
		messages.append(LintMessage("s-067", "Header element with a [val]se:label[/] semantic child, but without an [val]z3998:ordinal[/] semantic child.", se.MESSAGE_TYPE_WARNING, filename, LintSubmessage.from_nodes(nodes)))

	# Check for header elements with a `z3998:roman` semantic but without an `z3998:ordinal` semantic.
	# Exclude 4-digit numbers that start with `17`, `18`, or `19`, as those are likely years and not ordinals.
	nodes = dom.xpath("/html/body//*[re:test(name(), '^h[1-6]$')][contains(@epub:type, 'z3998:roman') and not(contains(@epub:type, 'z3998:ordinal'))] | /html/body//header/p[not(re:test(@epub:type, '\\bz3998:ordinal\\b')) and ((re:test(., '^[0-9,]+$') and not(re:test(., '^1[789][0-9]{2}'))) or re:test(@epub:type, '\\bz3998:roman\\b'))]")
	if nodes:
		messages.append(LintMessage("s-068", "Header element missing [val]z3998:ordinal[/] semantic.", se.MESSAGE_TYPE_WARNING, filename, LintSubmessage.from_nodes(nodes)))

	# Check for header elements with both a `title` and `z3998:ordinal` semantics.
	nodes = dom.xpath("/html/body//*[re:test(name(), '^h[1-6]$')][contains(@epub:type, 'title') and contains(@epub:type, 'z3998:ordinal')]")
	if nodes:
		messages.append(LintMessage("s-104", "Header element with incompatible semantics. [hint]Hint: Headers should be either [val]title[/] or [val]z3998:ordinal[/], not both.[/hint]", se.MESSAGE_TYPE_ERROR, filename, LintSubmessage.from_nodes(nodes)))

	# Check for `<body>` element without child `<section>` or `<article>`. Ignore the ToC because it has a unique structure.
	nodes = dom.xpath("/html/body[not(./*[name()='section' or name()='article' or (name()='nav' and re:test(@epub:type, '\\b(toc|loi)\\b'))])]")
	if nodes:
		messages.append(LintMessage("s-069", "[xhtml]<body>[/] element missing direct child [xhtml]<section>[/] or [xhtml]<article>[/] element.", se.MESSAGE_TYPE_ERROR, filename, LintSubmessage.from_node_tags(nodes)))

	# Check for `<h#>` without semantics; `<h#>` that have child elements (which likely have the correct semantics) are OK.
	nodes = dom.xpath("/html/body//*[re:test(name(), '^h[1-6]$')][not(@epub:type)][not(./*[not(name()='a' and contains(@epub:type, 'noteref'))])]")
	if nodes:
		messages.append(LintMessage("s-070", "[xhtml]<h#>[/] element without semantic inflection.", se.MESSAGE_TYPE_WARNING, filename, LintSubmessage.from_nodes(nodes)))

	# Check for sectioning elements with more than one heading element.
	nodes = dom.xpath("/html/body//*[name()='article' or name()='section'][count(./*[name()='header' or name()='hgroup' or re:test(name(), '^h[1-6]$')]) > 1]")
	if nodes:
		messages.append(LintMessage("s-071", "Sectioning element with more than one heading element.", se.MESSAGE_TYPE_ERROR, filename, LintSubmessage.from_node_tags(nodes)))

	# Check for some elements that only have a `<span>` child (including text inline to the parent).
	# But, exclude such elements that are `<p>` elements that have poetry-type parents.
	nodes = dom.xpath("/html/body//*[name() !='p' and not(ancestor-or-self::*[re:test(@epub:type, 'z3998:(poem|verse|song|hymn|lyrics)')])][./span[count(preceding-sibling::node()[normalize-space(.)]) + count(following-sibling::node()[normalize-space(.)])=0]]")
	if nodes:
		messages.append(LintMessage("s-072", "Element with single [xhtml]<span>[/] child. [hint]Hint: Remove the [xhtml]<span>[/] and promote its attributes to its parent element.[/hint]", se.MESSAGE_TYPE_ERROR, filename, LintSubmessage.from_nodes(nodes)))

	# Check for header elements that are missing both `se:label` and `z3998:ordinal` semantics.
	nodes = dom.xpath("/html/body//*[re:test(name(), '^h[1-6]$')][not(./*) and re:test(normalize-space(.), '^(Part|Book|Volume|Section|Act|Scene)\\s+[ixvIXVmcd]+$')]")
	if nodes:
		messages.append(LintMessage("s-073", "Header element that requires [val]se:label[/] and [val]z3998:ordinal[/] semantic children.", se.MESSAGE_TYPE_WARNING, filename, LintSubmessage.from_nodes(nodes)))

	# Check for table headers that don't have content, which is an accessibility issue.
	# Note that `@aria-label` and `@title` should (apparently) not be used for table headers.
	nodes = dom.xpath("/html/body//th[text() = '']")
	if nodes:
		messages.append(LintMessage("s-074", "[xhtml]<th>[/] element with no text content should be a [xhtml]<td>[/] element instead.", se.MESSAGE_TYPE_ERROR, filename, LintSubmessage.from_nodes(nodes)))

	# Check for incorrect children of `<body>`.
	nodes = dom.xpath("/html/body/*[name() != 'section' and name() != 'article' and name() != 'nav']")
	if nodes:
		messages.append(LintMessage("s-075", "[xhtml]<body>[/] element with direct child that isn’t [xhtml]<section>[/], [xhtml]<article>[/], or [xhtml]<nav>[/].", se.MESSAGE_TYPE_ERROR, filename, LintSubmessage.from_node_tags(nodes)))

	# Check for dedications with letter semantics.
	nodes = dom.xpath("/html/body//section[contains(@epub:type, 'dedication') and (descendant-or-self::*[contains(@epub:type, 'z3998:letter')] or .//*[re:test(@epub:type, 'z3998:(salutation|sender|valediction|recipient|postscript)')])]")
	if nodes:
		messages.append(LintMessage("s-076", "Dedication with letter semantics. [hint]Hint: Dedications are never letters, even if they appear to be addressed to someone.[/hint]", se.MESSAGE_TYPE_ERROR, filename, LintSubmessage.from_node_tags(nodes)))

	# Check for `<header>` preceded by non-sectioning elements.
	nodes = dom.xpath("/html/body//header[./preceding-sibling::*[not(re:test(name(), '^(section|div|article)$'))]]")
	if nodes:
		messages.append(LintMessage("s-077", "[xhtml]<header>[/] element preceded by non-sectioning element.", se.MESSAGE_TYPE_ERROR, filename, LintSubmessage.from_nodes(nodes)))

	# Check for `<footer>` followed by non-sectioning elements.
	nodes = dom.xpath("/html/body//footer[./following-sibling::*[not(re:test(name(), '^(section|div|article|figure)$'))]]")
	if nodes:
		messages.append(LintMessage("s-078", "[xhtml]<footer>[/] element followed by non-sectioning element.", se.MESSAGE_TYPE_ERROR, filename, LintSubmessage.from_nodes(nodes)))

	# Check for elements with no children and only white space contents.
	nodes = dom.xpath("/html/body//*[not(./*) and re:test(., '^\\s+$')]")
	if nodes:
		messages.append(LintMessage("s-079", "Element containing only white space.", se.MESSAGE_TYPE_ERROR, filename, LintSubmessage.from_nodes(nodes)))

	# Check for a play `<td>` that contains both inline text and block-level elements.
	# Note that we check any child of `<html>` because often `<body>` has the drama semantic.
	nodes = dom.xpath("/html//*[contains(@epub:type, 'z3998:drama')]//td[./text()[normalize-space(.)] and ./*[name() = 'p' or name() = 'blockquote' or name() = 'div']]")
	if nodes:
		messages.append(LintMessage("s-080", "[xhtml]<td>[/] in drama containing both inline text and a block-level element. [hint]Hint: All children of [xhtml]<td>[/] should either be only text, or only block-level elements.[/hint]", se.MESSAGE_TYPE_WARNING, filename, LintSubmessage.from_nodes(nodes)))

	# Check for `<p>` elements that follow `<figure>`, `<blockquote>`, or `<table>`, and start with a lowercase letter, but that don't have the `continued` class. Exclude matches whose first child is `<cite>`, so we don't match things like `<p><cite>—Editor</cite>`.
	nodes = dom.xpath("/html/body//p[preceding-sibling::*[1][name() = 'figure' or name() = 'blockquote' or name() = 'table'] and re:test(., '^([a-z]|—|…)') and not(contains(@class, 'continued')) and not(./*[1][self::cite])]")
	if nodes:
		messages.append(LintMessage("s-081", "[xhtml]<p>[/] preceded by [xhtml]<figure>[/], [xhtml]<blockquote>[/xhtml], or [xhtml]<table>[/], but without [val]continued[/] class.", se.MESSAGE_TYPE_WARNING, filename, LintSubmessage.from_nodes(nodes)))

	# Check for language tags transliterated into Latin script but missing `-Latn` suffix.
	nodes = dom.xpath("/html/body//*[re:test(@xml:lang, '^(he|ru|el|zh|bn|hi|sa|uk|yi|grc|ja|ko|ar)$') and re:test(., '[a-zA-Z]')]")
	if nodes:
		messages.append(LintMessage("s-082", "Element containing Latin script for a non-Latin-script language, but its [attr]@xml:lang[/] attribute value is missing the [val]-Latn[/] language tag suffix. [hint]Hint: For example Russian transliterated into Latin script would be [val]ru-Latn[/].[/hint]", se.MESSAGE_TYPE_ERROR, filename, LintSubmessage.from_nodes(nodes)))

	# Check for persona `<td>`s that have child `<p>` elements.
	nodes = dom.xpath("/html/body//td[contains(@epub:type, 'z3998:persona') and ./p]")
	if nodes:
		messages.append(LintMessage("s-083", "[xhtml]<td epub:type=\"z3998:persona\">[/] element with child [xhtml]<p>[/] element.", se.MESSAGE_TYPE_WARNING, filename, LintSubmessage.from_nodes(nodes)))

	# Check for incorrect semantics on some common publications.
	nodes = dom.xpath("/html/body//i[@epub:type='se:name.publication.book' and re:test(., '^(The )?(Iliad|Odyssey|Aeneid|Metamorphoses|Beowulf|Divine Comedy|Paradise Lost)$')]")
	if nodes:
		messages.append(LintMessage("s-084", "Poem has incorrect semantics.", se.MESSAGE_TYPE_ERROR, filename, LintSubmessage.from_nodes(nodes)))

	# Check for `Op. Cit.` in endnotes. `Op. Cit.` means `the previous reference` which doesn't make sense in popup endnotes. But, if the endnote has a book reference, then allow it as it might be referring to that.
	nodes = dom.xpath("/html/body//section[re:test(@epub:type, '\\bendnotes\\b')]/ol/li[(re:test(., '(Loc\\.|Op\\.) Cit\\.', 'i') or re:test(., '[^\\.]l\\.c\\.[^a-z]', 'i')) and not(.//*[contains(@epub:type, 'se:name.publication')])]")
	if nodes:
		messages.append(LintMessage("s-086", "[text]Op. Cit.[/] or [text]Loc. Cit.[/] in endnote. [hint]Hint: [text]Op. Cit.[/] and [text]Loc. Cit.[/] mean [text]the previous reference[/], which usually doesn’t make sense in a popup endnote. Such references should be expanded.[/hint]", se.MESSAGE_TYPE_WARNING, filename, LintSubmessage.from_node_tags(nodes)))

	# Check for half title pages missing subtitles.
	if ebook_flags["has_subtitle"]:
		# Make sure we exclude `<a>` because that appears in the ToC landmarks.
		nodes = dom.xpath("/html/body//*[name()!='a' and contains(@epub:type, 'halftitlepage') and not(.//*[contains(@epub:type, 'subtitle')])]")
		if nodes:
			# Try to get the subtitle node from the metadata.
			nodes = self.metadata_dom.xpath("/package/metadata/dc:title[@id=(translate(/package/metadata/meta[@property='title-type' and text()='subtitle']/@refines, '#', ''))]")
			messages.append(LintMessage("s-087", "Subtitle in metadata, but no subtitle in the half title page.", se.MESSAGE_TYPE_ERROR, self.metadata_file_path, LintSubmessage.from_nodes(nodes)))

	else:
		# Make sure we exclude `<a>` because that appears in the ToC landmarks.
		nodes = dom.xpath("/html/body//*[name()!='a' and contains(@epub:type, 'halftitlepage')]//*[contains(@epub:type, 'subtitle')]")
		if nodes:
			messages.append(LintMessage("s-088", "Subtitle in half title page, but no subtitle in metadata.", se.MESSAGE_TYPE_ERROR, filename, LintSubmessage.from_nodes(nodes)))

	# Check for MathML without `alttext`.
	nodes = dom.xpath("/html/body//m:math[not(@alttext)]")
	if nodes:
		messages.append(LintMessage("s-089", "MathML missing [attr]@alttext[/] attribute.", se.MESSAGE_TYPE_ERROR, filename, LintSubmessage.from_nodes(nodes)))

	# Check for common errors in language tags.
	# `gr` is often used instead of `el`, `sp` instead of `es`, and `ge` instead of `de` (`ge` is the Georgian geographic region subtag but not a language subtag itself).
	nodes = dom.xpath("//*[re:test(@xml:lang, '^(gr|sp|ge)$')]")
	if nodes:
		messages.append(LintMessage("s-090", "Invalid language tag.", se.MESSAGE_TYPE_ERROR, filename, LintSubmessage.from_node_tags(nodes)))

	# Check for `<span>` in poetry not followed by `<br/>`. Ignore `<span>`s that are roman or names, `<span>`s with `@xml:lang`, or `<span>`s that are part of a `<header>` or `<hgroup>`.
	nodes = dom.xpath("/html/body//*[re:test(@epub:type, 'z3998:(poem|verse|song|hymn)')]//p/span[not(re:test(@epub:type, '\\b(z3998:roman|se:name\\.)')) and not(@xml:lang) and following-sibling::*[1][name()='span'] and not(ancestor::header) and not(ancestor::hgroup)]")
	if nodes:
		messages.append(LintMessage("s-091", "[xhtml]<span>[/] not followed by [xhtml]<br/>[/] in poetry.", se.MESSAGE_TYPE_ERROR, filename, LintSubmessage.from_nodes(nodes)))

	# Check for nested `<abbr>` elements.
	nodes = dom.xpath("/html/body//abbr[./abbr]")
	if nodes:
		messages.append(LintMessage("s-093", "Nested [xhtml]<abbr>[/] element.", se.MESSAGE_TYPE_ERROR, filename, LintSubmessage.from_nodes(nodes)))

	# Check for language tags transliterated into Latin script with incorrect `-latn` suffix (lowercase `l`).
	nodes = dom.xpath("/html/body//*[re:test(@xml:lang, '-latn')]")
	if nodes:
		messages.append(LintMessage("s-094", "Element has an [attr]@xml:lang[/] attribute that incorrectly contains [val]-latn[/] instead of [val]-Latn[/].", se.MESSAGE_TYPE_ERROR, filename, LintSubmessage.from_nodes(nodes)))

	# Check for poetry/verse that has an `<hgroup>` but which doesn't have the correct text alignment.
	nodes = dom.xpath("/html/body//*[re:test(@epub:type, 'z3998:(hymn|poem|song|verse)')]//hgroup/p[@data-css-text-align != 'center']")
	if nodes:
		messages.append(LintMessage("s-095", "[xhtml]<p>[/] child of [xhtml]<hgroup>[/] in poetry/verse doesn’t have [css]text-align: center;[/] CSS.", se.MESSAGE_TYPE_ERROR, filename, LintSubmessage.from_nodes(nodes)))

	# Check that half titles without subtitles have the fulltitle semantic.
	nodes = dom.xpath("/html/body//*[name()!='a' and contains(@epub:type, 'halftitlepage')]/*[re:test(name(), '^h[1-6]$') and not(contains(@epub:type, 'fulltitle'))]")
	if nodes:
		messages.append(LintMessage("s-096", "Heading element in half title page missing [val]fulltitle[/] semantic.", se.MESSAGE_TYPE_ERROR, filename, LintSubmessage.from_node_tags(nodes)))

	# Check for missing `href` attributes, sometimes a leftover from PG transcriptions.
	nodes = dom.xpath("/html/body//a[not(@href)]")
	if nodes:
		messages.append(LintMessage("s-097", "[xhtml]<a>[/] element without [attr]@href[/] attribute.", se.MESSAGE_TYPE_ERROR, filename, LintSubmessage.from_nodes(nodes)))

	# Check for `<headers>`s with only one child.
	nodes = dom.xpath("/html/body/*[name() = 'section' or name() = 'article']/header[./*[not(name() = 'p') and not(preceding-sibling::* or following-sibling::*)]]")
	if nodes:
		messages.append(LintMessage("s-098", "[xhtml]<header>[/] element with only one child.", se.MESSAGE_TYPE_WARNING, filename, LintSubmessage.from_nodes(nodes)))

	# Check for `@lang` attributes.
	nodes = dom.xpath("//*[@lang]")
	if nodes:
		messages.append(LintMessage("s-102", "[attr]@lang[/] attribute detected. [hint]Hint: Use [attr]@xml:lang[/] instead.[/hint]", se.MESSAGE_TYPE_ERROR, filename, LintSubmessage.from_node_tags(nodes)))

	# Check for common missing roman semantics for `I`.
	regent_regex = r"(?:Charles|Edward|George|Henry|James|William) I\b"
	matches = source_file.findall(fr"King {regent_regex}|{regent_regex}’s")
	if matches:
		messages.append(LintMessage("s-103", "Probable missing semantics for a roman I numeral.", se.MESSAGE_TYPE_WARNING, filename, LintSubmessage.from_matches(matches)))

	# Check for `<thead>` elements with `<td>` descendants. Empty `<td/>` is allowed for accessibility reasons. Only check the first `<tr>`, because non-heading cells may be group in `<thead>` in following rows.
	nodes = dom.xpath("//thead/tr[count(preceding-sibling::*) = 0]/td[.!='']")
	if nodes:
		messages.append(LintMessage("s-108", "[xhtml]<thead>[/] element with non-empty [xhtml]<td>[/] descendant. [hint]Hint: Use [xhtml]<th>[/] instead.[/hint]", se.MESSAGE_TYPE_ERROR, filename, LintSubmessage.from_node_tags(nodes)))

	return messages

def _lint_xhtml_typography_checks(self: 'SeEpub', source_file: SourceFile, dom: EasyXmlTree, special_file: str | None, ebook_flags: dict[str, bool], missing_files: list[str]) -> tuple[list[LintMessage], list[str]]:
	"""
	Process typography checks on an `.xhtml` file.

	INPUTS
	source_file: The source file being checked.
	dom: The DOM of the file being checked.
	special_file: A string containing the type of special file the current file is, if any.
	ebook_flags: A dictionary containing several flags about an ebook.
	missing_files: A list of missing files.
	self

	OUTPUTS
	tuple
	"""

	messages: list[LintMessage] = []
	filename = source_file.filename

	# Check for punctuation outside quotes. We don't check single quotes because contractions are too common.
	line_matches = source_file.findall(fr"[\p{{Letter}}]+”[,\.](?!{se.WORD_JOINER} {se.WORD_JOINER}…)")
	if line_matches:
		messages.append(LintMessage("t-002", "Comma or period outside of double quote. Generally punctuation goes within single and double quotes.", se.MESSAGE_TYPE_WARNING, filename, LintSubmessage.from_matches(line_matches)))

	# Check for `ldquo` not correctly closed.
	# Ignore closing paragraphs, line breaks, and closing cells in case `ldquo` means `ditto mark`.
	matches = source_file.findall(r"“[^‘”]+?“")
	submessages: list[LintSubmessage] = LintSubmessage.from_matches([match for match in matches if "</p" not in match[0] and "<br/>" not in match[0] and "</td>" not in match[0]])

	# Xpath to check for opening quote in `<p>`, without a next child `<p>` that starts with an opening quote or an opening bracket (for editorial insertions within paragraphs of quotation); or that consists of only an ellipses (like an elided part of a longer quotation).
	# Matching `<p>`s can't have a poem/verse ancestor as formatting is often special for those.
	# Union that with short `<p>` elements (< 100 characters) that lack closing quote, and whose direct siblings do have closing quotes (to exclude runs of same-speaker dialog), and that is not within a `<blockquote>`, verse, or letter.
	# Union that with `<p>` elements that contain a missing closing quote, and have no following siblings, except if they're in verse, blockqutes, headers, tables, or lists.
	nodes = dom.xpath("""
				/html/body//p[re:test(., '“[^‘”]+$')][not(ancestor::*[re:test(@epub:type, 'z3998:(verse|poem|song|hymn|lyrics)')])][(following-sibling::*[1])[name()='p'][not(re:test(normalize-space(.), '^[“\\[]') or re:test(normalize-space(.), '^…$'))]]
				|
			    	/html/body//p[re:test(., '“[^‘”]+$') and not(re:test(., '[…:]$')) and string-length(normalize-space(.)) <=100][(following-sibling::*[1])[not(re:test(., '“[^”]+$'))] and (preceding-sibling::*[1])[not(re:test(., '“[^”]+$'))]][not(ancestor::*[re:test(@epub:type, 'z3998:(verse|poem|song|hymn|lyrics)')]) and not(ancestor::blockquote) and not (ancestor::*[contains(@epub:type, 'z3998:letter')])][(following-sibling::*[1])[name()='p'][re:test(normalize-space(.), '^[“\\[]') and not(contains(., 'continued'))]]
			    	|
			    	/html/body//p[re:test(., '“[^”]+$') and not(following-sibling::*) and not(ancestor::*[re:test(@epub:type, 'z3998:(poem|verse|hymn|song)') or re:test(name(), '^(blockquote|header|ol|ul|table)$')]) and not(parent::section[following-sibling::section[1]/p[1][re:test(., '^“')]])]
			    """)

	for node in nodes:
		# Use regex to select the relevant substring in the element, to help focus the user on where the problem is.
		submessages.append(LintSubmessage(regex.findall(r"“[^”]+</p>", node.to_string())[0], node.sourceline))

	if submessages:
		messages.append(LintMessage("t-003", "[text]“[/] missing matching [text]”[/]. [hint]Hint: When dialog from the same speaker spans multiple [xhtml]<p>[/] elements, it’s correct grammar to omit closing [text]”[/] until the last [xhtml]<p>[/] of dialog.[/hint]", se.MESSAGE_TYPE_WARNING, filename, submessages))

	# Check for `lsquo` not correctly closed.
	nodes = dom.xpath("//p[ (re:test(., '‘[^“’]+?‘') or (re:test(., '‘[^’]+”$') and not(re:test(., '“\\s?‘') or (following-sibling::*[1])[re:test(., '^“\\s?‘')]))) and not(ancestor-or-self::*[re:test(@epub:type, 'z3998:(hymn|poem|song|verse)')] or ./br)]")
	if nodes:
		messages.append(LintMessage("t-004", "[text]‘[/] missing matching [text]’[/].", se.MESSAGE_TYPE_WARNING, filename, LintSubmessage.from_nodes(nodes)))

	# Check for possessive `'s` within name italics, but not in ignored files like the colophon which we know have no possessives.
	# Allow some known exceptions like `Harper's`, etc.
	if filename.name not in IGNORED_FILENAMES:
		nodes = dom.xpath("/html/body//i[contains(@epub:type, 'se:name.') and re:test(., '’s$') and not(contains(@epub:type, 'se:name.publication.') and re:test(., '(Pearson’s|Harper’s|Blackwood’s|Fraser’s|Baedeker’s|Lloyd’s)$'))]")
		if nodes:
			messages.append(LintMessage("t-007", "Possessive [text]’s[/] within name italics. [hint]Hint: If the name in italics is doing the possessing, [text]’s[/] goes outside italics.[/hint]", se.MESSAGE_TYPE_WARNING, filename, LintSubmessage.from_nodes(nodes)))

	# Check for repeated punctuation, but first remove `&amp;` so we don't match `&amp;,`.
	matches = source_file.sub("&amp;", "").findall(r"[,;]{2,}.{0,20}")
	# Remove `<td>`s with repeated `”` as they are probably ditto marks.
	matches += source_file.sub(fr"<td[^>]*?>[”\s{se.NO_BREAK_SPACE}]+?(<a .+?epub:type=\"noteref\">.+?</a>)?</td>", "").findall(r"(?:“\s*“|”\s*”|’ ’|‘\s*‘).{0,20}")
	matches += source_file.findall(r"[\p{Letter}][,\.:;]\s[,\.:;]\s?[\p{Letter}<].{0,20}")
	matches += source_file.findall(r"[\p{Letter}]\.((</abbr>|</b>|</a>)|</abbr>(</b>|</a>))?\.</p>")
	if matches:
		messages.append(LintMessage("t-008", "Repeated punctuation.", se.MESSAGE_TYPE_WARNING, filename, LintSubmessage.from_matches(matches)))

	# Check for `nbsp` before times, except in the ToC, since no-break spaces are removed from `<title>`, which is used to generate ToC entries.
	nodes = dom.xpath(f"/html/body//*[not(ancestor-or-self::*[re:test(@epub:type, '\\btoc\\b')])]/text()[re:test(., '[0-9][^{se.NO_BREAK_SPACE}]?$')][(following-sibling::abbr[1])[re:test(., '^[ap]\\.m\\.$')]]", str)
	if nodes:
		messages.append(LintMessage("t-009", "Missing no-break space before time and [text]a.m.[/] or [text]p.m.[/].", se.MESSAGE_TYPE_WARNING, filename, [LintSubmessage(node[-10:] + "<abbr", node.getparent().sourceline) for node in nodes])) # type: ignore `node.getparent()` is provided by lxml "smart strings".

	# Check for times with periods instead of colons.
	# Only check `<p>`, because things like `<table>`/`<td>` are more likely to contain non-time numbers.
	# Exclude numbers preceded by equals, or succeeded by some measurements.
	# Also remove `<a>` first because they are likely to contain numbered section references.
	nodes = dom.xpath("/html/body//text()[re:test(., '[^=]\\s[0-9]{1,2}\\.[0-9]{2}(?![0-9′″°%]|\\.[0-9]|\\scubic|\\smetric|\\smeters|\\smiles|\\sfeet|\\sinches)') and not(ancestor::a or ancestor::table) and not(following-sibling::abbr[not(re:test(., '^[ap]\\.m\\.$'))]) ]/ancestor::*[1]")
	submessages = []
	for node in nodes:
		for time_match in regex.findall(r"(?<=[^=]\s)[0-9]{1,2}\.[0-9]{2}(?![0-9′″°%]|\.[0-9]|\scubic|\smetric|\smeters|\smiles|\sfeet|\sinches)", node.inner_text()):
			time = time_match.split(".")
			if not time[0].startswith("0") and int(time[0]) >= 1 and int(time[0]) <= 12 and int(time[1]) >= 0 and int(time[1]) <= 59:
				submessages.append(LintSubmessage(time_match, node.sourceline))

	if submessages:
		messages.append(LintMessage("t-010", "Time set with [text].[/] instead of [text]:[/].", se.MESSAGE_TYPE_WARNING, filename, submessages))

	# Check for missing punctuation before closing quotes.
	# Exclude signatures in footers as those are commonly quoted without ending punctuation.
	# Also ignore `<figcaption>` since they often don't need ending punctuation.
	# Also exclude very short paragraphs in epigraphs.
	# Also exclude titles and subtitles.
	nodes = dom.xpath("/html/body//p[not( re:test(@epub:type, '\\b(title|subtitle)\\b') or (parent::header or (ancestor-or-self::*[contains(@epub:type, 'epigraph')] and string-length(.) < 50) or parent::hgroup or ancestor::figcaption or (ancestor::footer and contains(@epub:type, 'z3998:signature'))) and position()=last()) and re:test(., '[a-z]+[”’]$')]")
	if nodes:
		messages.append(LintMessage("t-011", "Missing punctuation before closing quotes.", se.MESSAGE_TYPE_WARNING, filename, [LintSubmessage(node.to_string()[-30:], node.sourceline) for node in nodes]))

	# Check for whitespace before noterefs.
	# Do this early because we remove noterefs from headers later.
	# Allow noterefs that do not have preceding text/elements (for example a `see note X` ref that is the only child in a `<td>`).
	nodes = dom.xpath("/html/body//a[contains(@epub:type, 'noteref') and preceding-sibling::node()[normalize-space(.)] and re:test(preceding-sibling::node()[1], '\\s+$')]")
	if nodes:
		messages.append(LintMessage("t-012", "Illegal white space before noteref.", se.MESSAGE_TYPE_ERROR, filename, LintSubmessage.from_nodes(nodes)))

	# Check for period following Roman numeral, which is an old-timey style we must fix.
	# But ignore the numeral if it's the first item in a `<p>` element, as that suggests it might be a kind of list item.
	nodes = dom.xpath("/html/body//node()[name()='span' and contains(@epub:type, 'z3998:roman') and not(position()=1)][(following-sibling::node()[1])[re:test(., '^\\.\\s*[,\\?\\!:;a-z]')]]")
	if nodes:
		messages.append(LintMessage("t-013", "Roman numeral followed by a period. [hint]Hint: When in mid-sentence Roman numerals must not be followed by a period.[/hint]", se.MESSAGE_TYPE_WARNING, filename, [LintSubmessage(node.to_string() + ".", node.sourceline) for node in nodes]))

	# Check for two em dashes in a row.
	nodes = dom.xpath(f"/html/body//*[re:test(text(), '—{se.WORD_JOINER}*—+')]")
	if nodes:
		messages.append(LintMessage("t-014", "Two or more em dashes in a row found. [hint]Hint: Elided words should use the two- or three-em-dash Unicode character, and dialog ending in em dashes should only end in a single em dash.[/hint]", se.MESSAGE_TYPE_ERROR, filename, LintSubmessage.from_nodes(nodes)))

	# Check for money not separated by commas.
	nodes = dom.xpath("/html/body//*[(name() = 'p' or name() = 'td') and (re:test(., '[£\\$][0-9]{4,}') or re:test(., '(?<![0-9.])[0-9]{4,}(°|[\\s\\-]+(square\\s|meter|metre|inch|feet|foot|centi|kilo|milli|degree|dollar|pound|gram))'))]")
	if nodes:
		messages.append(LintMessage("t-015", "Numbers not grouped by commas. [hint]Hint: Separate numbers greater than 1,000 with commas at every three numerals.[/hint]", se.MESSAGE_TYPE_WARNING, filename, LintSubmessage.from_nodes(nodes)))

	# Check for `<abbr epub:type="z3998:*-name">` that doesn't contain spaces.
	nodes = dom.xpath("/html/body//abbr[re:test(@epub:type, '\\bz3998:[^\\s\"]+name\\b') and re:test(., '[A-Z]\\.[A-Z]\\.')]")
	if nodes:
		messages.append(LintMessage("t-016", "Initials in [xhtml]<abbr epub:type=\"z3998:*-name\">[/] not separated by spaces.", se.MESSAGE_TYPE_ERROR, filename, LintSubmessage.from_nodes(nodes)))

	if special_file != "colophon":
		# This file is not the colophon.
		# Check for ending punctuation inside italics that have semantics.
		# Ignore the colophon because paintings might have punctuation in their names.

		# This xpath matches `<b>` or `<i>` elements with `@epub:type="se:name..."`, that are not stage direction, whose last text node ends in punctuation.
		# Note that we check that the last node is a text node, because we may have `<abbr>` as the last node.
		nodes = dom.xpath("(//b | //i)[contains(@epub:type, 'se:name') and not(contains(@epub:type, 'z3998:stage-direction'))][(text()[last()])[re:test(., '[\\.,!\\?;:]$')]]")

		# Match `<b>` or `<i>` elements that are not stage directions, and that end in a comma followed by a lowercase letter.
		nodes += dom.xpath("(//b | //i)[not(contains(@epub:type, 'z3998:stage-direction'))][(text()[last()])[re:test(., ',$')] and following-sibling::node()[re:test(., '^\\s*[a-z]')] ]")

		# ...and also check for ending punctuation inside `<em>` elements, if it looks like a *part* of a clause instead of a whole clause.
		# If the `<em>` is preceded by an em dash or quotes, or if there's punctuation and a space before it, then it's presumed to be a whole clause.
		# The `++` is used to avoid catastrophic backtracking (https://github.com/standardebooks/tools/issues/1003)
		line_matches = [ (match.strip(), line_num) for (match, line_num) in source_file.findall(r"(?<!.[—“‘>]|[!\.\?…;:]\s)<em>(?:\w+?\s*)++[\.,\!\?;]</em>") if match.islower()]

		submessages = LintSubmessage.from_nodes(nodes) + LintSubmessage.from_matches(line_matches)
		if submessages:
			messages.append(LintMessage("t-017", "Ending punctuation inside formatting like bold, small caps, or italics. [hint]Hint: Ending punctuation is only allowed within formatting if the phrase is an independent clause.[/hint]", se.MESSAGE_TYPE_WARNING, filename, submessages))

	# Check for stage direction that ends in `?!` but also has a trailing period.
	nodes = dom.xpath("/html/body//i[contains(@epub:type, 'z3998:stage-direction') and re:test(., '\\.$') and not((./node()[last()])[name() = 'abbr']) and (following-sibling::node()[1])[re:test(., '^[\\.,:;!?]')]]")
	if nodes:
		messages.append(LintMessage("t-018", "Stage direction ending in period next to other punctuation. [hint]Hint: Remove trailing periods in stage direction.[/hint]", se.MESSAGE_TYPE_WARNING, filename, LintSubmessage.from_nodes(nodes)))

	# Check for single words that are in italics, but that have closing punctuation outside italics.
	# Outer wrapping match is so that `findall()` returns the entire match and not the subgroup.
	# The first regex also matches the first few characters before the first double quote; we use those for more sophisticated checks below, to give fewer false positives like `with its downy red hairs and its “<i xml:lang="fr">doigts de faune</i>.”`.
	line_matches = source_file.findall(r"((?:.{1,2}\s)?“<(i|em)[^>]*?>[^<]+?</\2>[\!\?\.])")
	line_matches += source_file.findall(r"([\.\!\?] <(i|em)[^>]*?>[^<]+?</\2>[\!\?\.])")

	# But, if we've matched a name of something, don't include that as an error. For example, `He said, “<i epub:type="se:name.publication.book">The Decameron</i>.”`.
	# We also exclude the match from the list if:
	# 1. The double quote is directly preceded by a lowercase letter and a space: `with its downy red hairs and its “<i xml:lang="fr">doigts de faune</i>.”`.
	# 2. The double quote is directly preceded by a lowercase letter, a comma, and a space, and the first letter within the double quote is lowercase: `In the original, “<i xml:lang="es">que era un Conde de Irlos</i>.”`.
	# 3. The text is a single letter that is not `I` or `a` (because then it is likely a mathematical variable).
	line_matches = [match for match in line_matches if "epub:type=\"se:name." not in match[0] and "epub:type=\"z3998:taxonomy" not in match[0] and not regex.match(r"^[\p{Lowercase_Letter}’]+\s“", match[0]) and not regex.match(r"^[\p{Lowercase_Letter}’]+,\s“[\p{Lowercase_Letter}]", se.formatting.remove_tags(match[0])) and not regex.match(r"^.*?<.+?>[^Ia]<.+?>", match[0])]
	if line_matches:
		messages.append(LintMessage("t-019", "Punctuation outside italics. [hint]Hint: When a complete clause is italicized, ending punctuation except commas must be within containing italics.[/hint]", se.MESSAGE_TYPE_WARNING, filename, LintSubmessage.from_matches(line_matches)))

	# Check for punctuation after endnotes.
	nodes = dom.xpath(f"/html/body//a[contains(@epub:type, 'noteref')][(following-sibling::node()[1])[re:test(., '^[^\\s<–\\]\\)—{se.WORD_JOINER}a-zA-Z0-9]')]]")
	if nodes:
		messages.append(LintMessage("t-020", "Endnote link inside punctuation. [hint]Hint: Endnote links must be outside of punctuation, including quotation marks.[/hint]", se.MESSAGE_TYPE_WARNING, filename, LintSubmessage.from_node_tags(nodes)))

	# Check for correct typography around measurements like `2 ft.`.
	# But first remove `@href` and `@id` attributes, because URLs and IDs may contain strings that look like measurements.
	# Note that while we check `m,min` (minutes) and `h,hr` (hours) we don't check `s` (seconds) because we get too many false positives on years, like `the 1540s`.
	matches = source_file.sub(r"(href|id)=\"[^\"]*?\"", "").findall(fr"\b[1-9][0-9]*[{se.NO_BREAK_SPACE}\-]?(?:[mck]?[mgl]|ft|in|min?|h|sec|hr)\.?\b")
	# Exclude number ordinals, they're not measurements.
	matches = [match for match in matches if not regex.search(r"(st|nd|rd|th)", match[0])]
	if matches:
		messages.append(LintMessage("t-021", "Measurement not to standard. [hint]Hint: Numbers are followed by a no-break space and abbreviated units require an [xhtml]<abbr>[/] element. See [path][link=https://standardebooks.org/manual/1.0.0/8-typography#8.8.5]semos://1.0.0/8.8.5[/][/].[/hint]", se.MESSAGE_TYPE_WARNING, filename, LintSubmessage.from_matches(matches)))

	# Check for `nbsp` within `<abbr epub:type="z3998:*-name">`, which is redundant.
	nodes = dom.xpath(f"/html/body//abbr[re:test(@epub:type, '\\bz3998:[^\\s\"]+name\\b') and contains(text(), '{se.NO_BREAK_SPACE}')]")
	if nodes:
		messages.append(LintMessage("t-022", "No-break space in [xhtml]<abbr epub:type=\"z3998:*-name\">[/].", se.MESSAGE_TYPE_WARNING, filename, LintSubmessage.from_nodes(nodes)))

	# Check for trailing commas inside `<i>` tags at the close of dialog.
	# More sophisticated version of: `\b[^\s]+?,</i>”`.
	nodes = dom.xpath("/html/body//i[re:test(., ',$')][(following-sibling::node()[1])[starts-with(., '”')]]")
	if nodes:
		messages.append(LintMessage("t-023", "Comma inside [xhtml]<i>[/] element before closing dialog.", se.MESSAGE_TYPE_WARNING, filename, [LintSubmessage(node.to_string() + "”", node.sourceline) for node in nodes]))

	# Check for quotation marks in italicized dialog.
	nodes = dom.xpath("/html/body//i[@xml:lang][starts-with(., '“') or re:test(., '”$')]")
	if nodes:
		messages.append(LintMessage("t-024", "Italics outside quotation marks. [hint]Hint: When italicizing language in dialog, italics go inside quotation marks.[/hint]", se.MESSAGE_TYPE_WARNING, filename, LintSubmessage.from_nodes(nodes)))

	# Check `@alt` attributes on images, except for the logo.
	nodes = dom.xpath("/html/body//img[not(re:test(@src, '/(logo|titlepage)\\.(svg|png)$'))]")
	img_no_alt: list[EasyXmlElement] = []
	img_alt_not_typogrified: list[EasyXmlElement] = []
	img_alt_lacking_punctuation: list[EasyXmlElement] = []
	svg_mismatched_alts: list[EasyXmlElement] = []
	for node in nodes:
		img_src = node.get_attr("src")

		if "titlepage.svg" not in img_src:
			ebook_flags["has_images"] = True # Save for a later check.

		alt = node.get_attr("alt")

		if alt:
			# Check for non-typogrified `img@alt` attributes.
			if regex.search(r"""('|"|--|\s-\s|&quot;)""", alt):
				img_alt_not_typogrified.append(node)

			# Check `@alt` attributes not ending in punctuation.
			# Ignore `<img>` that is in `<p>`, as such images are likely to require `@alt` attributes that are running text.
			if filename.name not in IGNORED_FILENAMES and not regex.search(r"""[\.\!\?]”?$""", alt) and node.parent and not node.parent.tag == "p":
				img_alt_lacking_punctuation.append(node)

			# Check that `@alt` attributes match SVG titles.
			if img_src and img_src.endswith("svg"):
				title_text = ""
				image_ref = img_src.split("/").pop()
				try:
					svg_path = se.abspath_relative_to(Path(img_src), filename)
					svg_dom = self.get_dom(svg_path)
					try:
						title_text = svg_dom.xpath("/svg/title")[0].text
					except Exception:
						messages.append(LintMessage("s-027", "[xhtml]<title>[/] element missing.", se.MESSAGE_TYPE_ERROR, svg_path))

					if title_text != "" and alt != "" and title_text != alt:
						svg_mismatched_alts.append(node)

				except FileNotFoundError:
					missing_files.append(str(Path("images") / image_ref))

		else:
			img_no_alt.append(node)

	if svg_mismatched_alts:
		messages.append(LintMessage("s-022", "SVG [xhtml]<title>[/] element doesn’t match its [xhtml]<img>[/] [attr]@alt[/] attribute text.", se.MESSAGE_TYPE_ERROR, filename, LintSubmessage.from_nodes(svg_mismatched_alts)))


	if img_alt_not_typogrified:
		messages.append(LintMessage("t-025", "Non-typogrified [text]'[/], [text]\"[/] (as [xhtml]&quot;[/]), or [text]--[/] in image [attr]@alt[/] attribute.", se.MESSAGE_TYPE_ERROR, filename, LintSubmessage.from_node_tags(img_alt_not_typogrified)))
	if img_alt_lacking_punctuation:
		messages.append(LintMessage("t-026", "[attr]@alt[/] attribute doesn’t end with punctuation. [hint]Hint: [attr]@alt[/] attributes must be composed of complete sentences ending in appropriate punctuation.[/hint]", se.MESSAGE_TYPE_ERROR, filename, LintSubmessage.from_node_tags(img_alt_lacking_punctuation)))
	if img_no_alt:
		messages.append(LintMessage("s-004", "[xhtml]<img>[/] element missing [attr]@alt[/] attribute.", se.MESSAGE_TYPE_ERROR, filename, LintSubmessage.from_node_tags(img_no_alt)))

	# Check for low-hanging misquoted fruit.
	line_matches = source_file.findall(r"[\p{Letter}]+[“‘]")
	line_matches += source_file.findall(r"[^>]+</(?:em|i|b|span)>‘[\p{Lowercase_Letter}]+")
	if line_matches:
		messages.append(LintMessage("t-028", "Possible mis-curled quotation mark.", se.MESSAGE_TYPE_WARNING, filename, LintSubmessage.from_matches(line_matches)))

	# Check for periods followed by lowercase.
	temp_xhtml = source_file.sub(r"<title[^>]*?>.+?</title>", "") # Remove `<title>` because it might contain something like `<title>Chapter 2: The Antechamber of M. de Tréville</title>`.
	temp_xhtml = temp_xhtml.sub(r"<abbr[^>]*?>", "<abbr>") # Replace things like `<abbr xml:lang="la">`.
	temp_xhtml = temp_xhtml.sub(r"<img[^>]*?>", "") # Remove `img@alt` attributes.
	temp_xhtml = temp_xhtml.sub("A.B.C.", "X") # Remove `A.B.C.`, which is not an abbreviation.
	temp_xhtml = temp_xhtml.sub("X.Y.Z.", "X") # Remove `X.Y.Z.`, which is usually used in the same sense as `A.B.C.` and is also not an abbreviation.
	# Note the regex also excludes preceding numbers, so that we can have inline numbering like:
	# `A number of questions: 1. regarding those who make heretics; 2. concerning those who were made heretics...`
	matches = temp_xhtml.findall(r"[^\s0-9]+\.\s+[\p{Lowercase_Letter}](?!’[\p{Uppercase_Letter}])[\p{Lowercase_Letter}]+")
	# If `<abbr>` is in the match, remove it from the matches so we exclude things like `<abbr>et. al.</abbr>`.
	matches = [match for match in matches if "<abbr>" not in match[0]]
	if matches:
		messages.append(LintMessage("t-029", "Period followed by lowercase letter. [hint]Hint: Abbreviations require an [xhtml]<abbr>[/] element.[/hint]", se.MESSAGE_TYPE_WARNING, filename, LintSubmessage.from_matches(matches)))

	# Check for initialisms without periods, except `se:era`, which are initialisms styled without periods.
	nodes = [node for node in dom.xpath("/html/body//abbr[contains(@epub:type, 'z3998:initialism') and not(re:test(@epub:type, 'se:era|z3998:personal-name')) and not(re:test(., '^[0-9]*([a-zA-Z]\\.)+[0-9]*$'))]") if node.text not in INITIALISM_EXCEPTIONS]
	if nodes:
		messages.append(LintMessage("t-030", "Initialism with spaces or without periods.", se.MESSAGE_TYPE_WARNING, filename, LintSubmessage.from_nodes(nodes)))

	nodes = dom.xpath("/html/body//*[re:test(text(), '\\bA\\s*B\\s*C\\s*\\b')]")
	if nodes:
		messages.append(LintMessage("t-031", "[text]A B C[/] must be set as [text]A.B.C.[/] [hint]Hint: [text]A.B.C.[/] isn’t an abbreviation unless used in the sense of [text]A.B.C. store[/].[/hint]", se.MESSAGE_TYPE_WARNING, filename, LintSubmessage.from_nodes(nodes)))

	# Check for abbreviations followed by periods.
	# But we exclude some SI units, which don't take periods; abbreviations ending in numbers for example in stage directions; abbreviations like `r^o` (recto) that contain `<sup>`; and some Imperial abbreviations that are multi-word.
	nodes = dom.xpath("/html/body//abbr[(contains(@epub:type, 'z3998:initialism') or re:test(@epub:type, 'z3998:[^\\s]+?name') or not(@epub:type))][not(re:test(., '[cmk][mgl]')) and not(re:test(., '[0-9]$')) and not(./sup) and not(re:test(@epub:type, '\\bse:era\\b')) and not(re:test(@class, '\\b(era|temperature|compound)\\b')) and not(re:test(text(), '^(mpg|mph|hp|TV|4to|8vo|12mo|16mo|18mo|32mo)$'))][following-sibling::text()[1][starts-with(self::text(), '.')]]")
	if nodes:
		messages.append(LintMessage("t-032", "Initialism or name followed by period. [hint]Hint: Periods go within [xhtml]<abbr>[/]. [xhtml]<abbr>[/]s containing periods that end a clause require the [class]eoc[/] class.[/hint]", se.MESSAGE_TYPE_WARNING, filename, [LintSubmessage(f"{node.to_string()}.", node.sourceline) for node in nodes]))

	# Check for space after dash.
	nodes = dom.xpath("/html/body//*[name()='p' or name()='span' or name='em' or name='i' or name='b' or name='strong'][not(self::comment())][re:test(., '[a-zA-Z]-\\s(?!(and|or|nor|to|und|…)\\b)')]")
	if nodes:
		messages.append(LintMessage("t-033", "Space after dash.", se.MESSAGE_TYPE_ERROR, filename, LintSubmessage.from_nodes(nodes)))

	# Check for `<cite>` preceded by em dash.
	nodes = dom.xpath("/html/body//cite[(preceding-sibling::node()[1])[re:test(., '—$')]]")
	if nodes:
		messages.append(LintMessage("t-034", "[xhtml]<cite>[/] element preceded by em dash. [hint]Hint: em dashes go within [xhtml]<cite>[/] elements.[/hint]", se.MESSAGE_TYPE_WARNING, filename, LintSubmessage.from_nodes(nodes)))

	# Check for `<cite>` without preceding space in text node. (Preceding `(` or `[` are also OK.)
	nodes = dom.xpath("/html/body//cite[(preceding-sibling::node()[1])[not(re:test(., '[\\[\\(\\s]$'))]]")
	if nodes:
		messages.append(LintMessage("t-035", "[xhtml]<cite>[/] element not preceded by space.", se.MESSAGE_TYPE_WARNING, filename, LintSubmessage.from_nodes(nodes)))

	# Check for partially obscured years in which the last year is an em dash.
	nodes = dom.xpath("/html/body//p[re:test(.,	 '1\\d{2}⁠—[^“’A-Za-z<]')]")
	if nodes:
		messages.append(LintMessage("t-036", "Em dash used to obscure single digit in year. [hint]Hint: Use a hyphen instead.[/hint]", se.MESSAGE_TYPE_ERROR, filename, LintSubmessage.from_nodes(nodes)))

	# Check for `rdquo` preceded by space (but not preceded by a `rsquo`, which might indicate a nested quotation).
	nodes = dom.xpath("/html/body//p[re:test(., '[^’]\\s”')]")
	if nodes:
		messages.append(LintMessage("t-037", "[text]”[/] preceded by space.", se.MESSAGE_TYPE_WARNING, filename, LintSubmessage.from_nodes(nodes)))

	# Check obviously miscurled quotation marks.
	nodes = dom.xpath("/html/body//p[re:test(., '“$')]")
	if nodes:
		messages.append(LintMessage("t-038", "[text]“[/] before closing [xhtml]</p>[/].", se.MESSAGE_TYPE_WARNING, filename, LintSubmessage.from_nodes(nodes)))

	# Check for some known initialisms with incorrect possessive apostrophes.
	nodes = dom.xpath("/html/body//abbr[text()='I.O.U.'][(following-sibling::node()[1])[starts-with(., '’s')]]")
	if nodes:
		messages.append(LintMessage("t-039", "Initialism followed by [text]’s[/]. [hint]Hint: Plurals of initialisms aren’t followed by [text]’[/].[/hint]", se.MESSAGE_TYPE_WARNING, filename, [LintSubmessage(node.to_string() + "’s", node.sourceline) for node in nodes]))

	# Check if a subtitle ends in a text node with a terminal period; or if it ends in an `<i>` node containing a terminal period.
	nodes = dom.xpath("/html/body//*[self::h1 or self::h2 or self::h3 or self::h4 or self::h5 or self::h6]/*[contains(@epub:type, 'subtitle')][(./text())[last()][re:test(., '\\.$')] or (./i)[last()][re:test(., '\\.$')]]")
	if nodes:
		messages.append(LintMessage("t-040", "Subtitle with illegal ending period.", se.MESSAGE_TYPE_WARNING, filename, LintSubmessage.from_nodes(nodes)))

	# If we don't include preceding characters, the regex is 6x faster.
	matches = source_file.findall(r"[^…]\s[!?;:,].{0,10}")
	if matches:
		messages.append(LintMessage("t-041", "Illegal space before punctuation.", se.MESSAGE_TYPE_ERROR, filename, LintSubmessage.from_matches(matches)))

	# Check for `rsquo` and `lsquo` used as breathing marks in Greek.
	# We can't merge this with `t-073` because given the quote + Greek character, we can't easily decide what the correct precomposed Unicode character should be (i.e. `‘Ε` -> `Ἑ`), so we give a generic message instead.
	# Also note that we have to use the basic Greek character range instead of a Unicode property like `\p{Script=Greek}` because xpath regex doesn't support Unicode properties.
	nodes = dom.xpath("/html/body//*[(@xml:lang='grc' or @xml:lang='el') and re:test(., '(^|\\s)[’‘][α-ωΑ-Ω]')]")
	if nodes:
		messages.append(LintMessage("t-042", "[text]‘[/] used for Greek dasia or [text]’[/] used for Greek psili. [hint]Hint: Use a single precomposed Unicode character, or a combining mark if a precomposed character doesn’t exist.[/hint]", se.MESSAGE_TYPE_ERROR, filename, LintSubmessage.from_nodes(nodes)))

	# Check for a list of some common English loan words that used to be italicized as foreign, but are no longer.
	nodes = dom.xpath("/html/body//*[@data-css-font-style='italic' and re:test(., '^(fianc[eé]+|divorc[eé]+|menu|recherch[eé]|tour-de-force|outr[eé]|d[ée]but(ante)?|apropos|[eé]lite|prot[ée]g[ée]+|chef|salon|r[eé]gime|contretemps|[eé]clat|aides?|entr[ée]+|t[eê]te-[aà]-t[eê]tes?|blas[eé]|bourgeoisie|vingt-et-un)$')]")
	if nodes:
		messages.append(LintMessage("t-043", "Non-English loan word set in italics, when modern typography omits italics. [hint]Hint: A word may be correctly italicized when emphasis is desired, if the word is meant to be pronounced with an accent, or if the word is part of non-English speech.[/hint]", se.MESSAGE_TYPE_WARNING, filename, LintSubmessage.from_nodes(nodes)))

	# Check for comma after leading `Or` in subtitles.
	nodes = dom.xpath("/html/body//*[contains(@epub:type, 'subtitle') and re:test(text(), '^Or\\s')]")
	if nodes:
		messages.append(LintMessage("t-044", "Leading [text]Or[/] in subtitle missing trailing comma.", se.MESSAGE_TYPE_WARNING, filename, LintSubmessage.from_nodes(nodes)))

	# Check for personas that are italicized. Use `re:test()` instead of contains to avoid catching `z3998:personal-name`.
	nodes = dom.xpath("/html/body//*[re:test(@epub:type, 'z3998:persona\\b') and @data-css-font-style = 'italic']")
	if nodes:
		messages.append(LintMessage("t-045", "Element has [val]z3998:persona[/] semantic and is also set in italics.", se.MESSAGE_TYPE_ERROR, filename, LintSubmessage.from_nodes(nodes)))

	matches = source_file.findall("῾")
	if matches:
		messages.append(LintMessage("t-046", "[text]῾[/] (U+1FFE) detected. [hint]Hint: Use [text]ʽ[/] (U+02BD) instead.[/hint]", se.MESSAGE_TYPE_ERROR, filename, LintSubmessage.from_matches(matches)))

	# Check for all-caps first paragraphs in `<section>`s/`<article>`s.
	# Note that we don't check for small-caps CSS, because there are lots of legitimate cases for that, and it would generate too many false positives.
	# If we *did* want to do that, this xpath after the last `re:test()` would help: `or ./*[not(preceding-sibling::node()[normalize-space(.)]) and @data-css-font-variant='small-caps' and following-sibling::node()[1][self::text()]]`.
	nodes = dom.xpath("/html/body//*[(name() = 'section' or name() = 'article') and not(contains(@epub:type, 'dedication') or contains(@epub:type, 'z3998:letter'))]/p[1][re:test(normalize-space(.), '^[“’]?(?:[A-Z’]+\\s){2,}')]")
	if nodes:
		messages.append(LintMessage("t-048", "Chapter opening text in all caps.", se.MESSAGE_TYPE_ERROR, filename, LintSubmessage.from_nodes(nodes)))

	# Check for two-em-dashes used for elision instead of three-em-dashes.
	matches = source_file.findall(fr"[^{se.WORD_JOINER}\p{{Letter}}”]⸺[^“{se.WORD_JOINER}\p{{Letter}}].*")
	if matches:
		messages.append(LintMessage("t-049", "Two-em-dash used for eliding an entire word. [hint]Hint: Use a three-em-dash.[/hint]", se.MESSAGE_TYPE_WARNING, filename, LintSubmessage.from_matches(matches)))

	# Check that possessives appear within persona blocks.
	nodes = dom.xpath("/html/body//b[contains(@epub:type, 'z3998:persona') and ./following-sibling::node()[1][re:test(., '^’s?')]]")
	if nodes:
		messages.append(LintMessage("t-050", "Possessive [text]’s[/] or [text]’[/] outside of element with [val]z3998:persona[/] semantic.", se.MESSAGE_TYPE_WARNING, filename, LintSubmessage.from_nodes(nodes)))

	# Check for quotations that carry to the next paragraph, but the next paragraph has no opening quotation mark.
	# Exclude `<p>` in `<blockquote>` because often that has different formatting.
	nodes = dom.xpath("/html/body//p[re:test(., '“[^”]+$') and not(./ancestor::blockquote) and not(./ancestor::*[re:test(@epub:type, 'z3998:(verse|hymn|song|poem)')]) and ./following-sibling::*[1][name() = 'p' and re:test(normalize-space(), '^[^“]')]]")
	if nodes:
		messages.append(LintMessage("t-051", "Dialog in [xhtml]<p>[/] that continues to the next [xhtml]<p>[/], but the next [xhtml]<p>[/] doesn’t begin with [text]“[/].", se.MESSAGE_TYPE_WARNING, filename, LintSubmessage.from_nodes(nodes)))

	# Check for stage direction without ending punctuation. We only want to consider stage direction that is not an interjection in a parent clause.
	# We match if the stage direction ends in lowercase, and if there's no following node, or if there's a following node that doesn't begin in lowercase or an em dash or semicolon (which suggests an interjection).
	nodes = dom.xpath(f"/html/body//i[@epub:type='z3998:stage-direction' and re:test(., '[a-z]$') and re:test(., '^[A-Z]') and (not(./following-sibling::node()[normalize-space(.)]) or ./following-sibling::node()[1][re:test(normalize-space(.), '^[^{se.WORD_JOINER}—;a-z]')])]")
	if nodes:
		messages.append(LintMessage("t-052", "Stage direction without ending punctuation. [hint]Hint: Ending punctuation is optional in stage direction that is an interjection in a parent clause, and such interjections should begin with a lowercase letter.[/hint]", se.MESSAGE_TYPE_WARNING, filename, LintSubmessage.from_nodes(nodes)))

	# Check for stage direction starting in lowercase.
	# We only want to consider stage direction that is not an interjection in a parent clause.
	# We match if the stage direction starts with a lowercase, and if there's no preceding node, or if there is a preceding node and it doesn't end in a lowercase letter or a small subset of conjoining punctuation.
	nodes = dom.xpath("/html/body//i[@epub:type='z3998:stage-direction' and re:test(., '^[a-z]') and (not(./preceding-sibling::node()[normalize-space(.)]) or ./preceding-sibling::node()[1][re:test(normalize-space(.), '[^a-z:—,;…]$')])]")
	if nodes:
		messages.append(LintMessage("t-053", "Stage direction starting in lowercase letter.", se.MESSAGE_TYPE_WARNING, filename, LintSubmessage.from_nodes(nodes)))

	# Epigraphs that are entirely non-English should still be in italics, not Roman.
	nodes = dom.xpath("/html/body//*[contains(@epub:type, 'epigraph') or contains(@epub:type, 'se:bridgehead')]//p[./i[@xml:lang and @data-css-font-style='normal' and ( (./preceding-sibling::node()='“' and ./following-sibling::node()='”') or not(./preceding-sibling::node()[normalize-space(.)] or ./following-sibling::node()[normalize-space(.)]) ) ]]")
	if nodes:
		messages.append(LintMessage("t-054", "Epigraphs is entirely non-English, but is set in Roman. [hint]Hint: Set it in italics.[/hint]", se.MESSAGE_TYPE_WARNING, filename, LintSubmessage.from_nodes(nodes)))

	# Check for lone acute accents, which should always be combined or swapped for a more accurate Unicode chararacter.
	matches = source_file.findall("´")
	if matches:
		messages.append(LintMessage("t-055", "Lone acute accent ([val]´[/]). [hint]Hint: Use a more accurate Unicode character like prime for coordinates or measurements, or combining accent or breathing mark for Greek text.[/hint]", se.MESSAGE_TYPE_ERROR, filename, LintSubmessage.from_matches(matches)))

	# Check for degree confusable.
	nodes = dom.xpath("/html/body//*[re:test(text(), '[0-9]+º')]")
	if nodes:
		messages.append(LintMessage("t-056", "Masculine ordinal indicator ([val]º[/]) used instead of degree symbol ([val]°[/]). [hint]Hint: The masculine ordinal indicator may be appropriate for ordinal numbers read as Latin, i.e. [val]12º[/] reading [val]duodecimo[/].[/hint]", se.MESSAGE_TYPE_WARNING, filename, LintSubmessage.from_nodes(nodes)))

	# Check for `<p`> starting in lowercase.
	# Exclude `<p>` starting in constructs like `(a)` or `a.` as they may be numbered lists.
	nodes = dom.xpath("/html/body//p[not(ancestor::blockquote or ancestor::figure or ancestor::ol[not(ancestor::section[contains(@epub:type, 'endnotes')])] or ancestor::ul or ancestor::table or ancestor::hgroup or preceding-sibling::*[1][name() = 'hr']) and not(contains(@class, 'continued') or re:test(@epub:type, 'z3998:(signature|valediction)')) and not(./*[1][name() = 'math' or name() = 'var' or re:test(@epub:type, 'z3998:(grapheme|roman)')]) and re:test(., '^[^A-Za-z0-9]?[a-z]') and not(re:test(., '^\\([a-z0-9]\\.?\\)\\.?')) and not(re:test(., '^[a-z0-9]\\.\\s'))]")

	# We have to additionally filter using the `regex` library, because often a sentence may begin with an uppercase *accented* letter, and xpath's limited regex implementation doesn't support Unicode classes.
	nodes = [node for node in nodes if regex.match(r"^[^\p{Letter}0-9]?[\p{Lowercase_Letter}]", node.inner_text())]

	if nodes:
		messages.append(LintMessage("t-057", "[xhtml]<p>[/] starting with lowercase letter. [hint]Hint: [xhtml]<p>[/] that continues text after a [xhtml]<blockquote>[/] requires the [class]continued[/] class; and use [xhtml]<br/>[/] to split one clause over many lines.[/hint]", se.MESSAGE_TYPE_WARNING, filename, LintSubmessage.from_nodes(nodes)))

	# Check for illegal characters.
	matches = source_file.findall(fr"({se.UNICODE_BOM}|{se.SHY_HYPHEN})")
	if matches:
		messages.append(LintMessage("t-058", "Illegal character.", se.MESSAGE_TYPE_ERROR, filename, [LintSubmessage(m[0].encode("unicode_escape").decode().replace("\\u", "U+").upper(), m[1]) for m in matches]))

	# Check for period in `<cite>` in endnotes.
	nodes = dom.xpath("/html/body//section[re:test(@epub:type, '\\bendnotes\\b')]/ol/li//cite[not((./node()[last()])[name() = 'abbr']) and ./following-sibling::*[1][contains(@epub:type, 'backlink')] and re:test(., '^—') and ( (re:test(., '\\.$') and ./following-sibling::node()[re:test(., '^\\s*$')]) or ./following-sibling::node()[re:test(., '^\\.\\s*$')])]")
	if nodes:
		messages.append(LintMessage("t-059", "Period at the end of [xhtml]<cite>[/] element before endnote backlink.", se.MESSAGE_TYPE_WARNING, filename, LintSubmessage.from_nodes(nodes)))

	# Check for Bible verses in old-style notation.
	nodes = dom.xpath("/html/body//*[(name()='p' or name()='cite' or re:test(name(), '^h[1-6]$')) and .//node()[re:test(., '(Genesis|Gen\\.|Exodus|Ex\\.|Exod\\.|Leviticus|Lev\\.|Numbers|Num\\.|Deuteronomy|Deut\\.|Joshua|Josh\\.|Judges|Judg\\.|Ruth|Samuel|Sam\\.|Kings|Kgs\\.|Chronicles|Chr\\.|Chron\\.|Ezra|Nehemiah|Neh\\.|Esther|Esth\\.|Job|Psalm|Psalms|Ps\\.|Pss\\.|Proverbs|Prov\\.|Ecclesiastes|Ecc\\.|Eccl\\.|Solomon|Songs?|Sol\\.|Isaiah|Is\\.|Isa\\.|Jeremiah|Jer\\.|Lamentations|Lam\\.|Ezekiel|Ez\\.|Ezek\\.|Daniel|Dan\\.|Hosea|Hos\\.|Joel|Amos|Obadiah|Obad\\.|Jonah|Jon\\.|Micah|Mic\\.|Nahum|Nah\\.|Habakkuk|Hab\\.|Zephaniah|Zeph\\.|Haggai|Hag\\.|Zechariah|Zech\\.|Malachi|Mal\\.|Tobit|Tob\\.|Judith|Jdt\\.|Sirach|Sir\\.|Ecclesiasticus|Baruch|Bar\\.|Maccabees|Macc\\.|Esdras|Esd\\.|Manasseh|Manasses|Man\\.|Wis\\.|Matthew|Matt\\.|Mark|Luke|John|Acts|Romans|Rom\\.|Corinthians|Cor\\.|Corinth\\.|Galatians|Gal\\.|Ephesians|Eph\\.|Philippians|Phil\\.|Philipp\\.|Colossians|Col\\.|Coloss\\.|Thessalonians|Thes\\.|Thess\\.|Timothy|Tim\\.|Titus|Tit\\.|Philemon|Phlm\\.|Hebrews|Heb\\.|James|Jas\\.|Peter|Pet\\.|Jude|Revelation|Revelations|Rev\\.),?\\s*$') and following-sibling::node()[position() = 1 or position() = 2][contains(@epub:type, 'z3998:roman') and following-sibling::node()[1][re:test(., '^\\s*[\\.,]?\\s+[0-9]')]]]]")
	if nodes:
		messages.append(LintMessage("t-060", "Old style Bible citation.", se.MESSAGE_TYPE_WARNING, filename, LintSubmessage.from_nodes(nodes)))

	# Check for summary-style bridgeheads not ending in punctuation.
	# Decide if it's a summary-style bridgehead if it contains two or more em dashes. We use Python regex because xpath can't count the number of occurances of a string.
	nodes = dom.xpath("/html/body//*[contains(@epub:type, 'se:bridgehead') and re:test(., '[^\\.\\!\\?”]”?$')]")
	nodes = [node for node in nodes if len(regex.findall(r"—", node.to_string())) >= 2]
	if nodes:
		messages.append(LintMessage("t-061", "Summary-style bridgehead without ending punctuation.", se.MESSAGE_TYPE_WARNING, filename, LintSubmessage.from_nodes(nodes)))

	# Check for uppercased `am`/`pm`, except for if they have an `epub:type`, or when uppercased in titles, or in the nav document.
	if not dom.xpath("//nav[contains(@epub:type, 'toc')]"):
		nodes = dom.xpath("/html/body//abbr[re:test(., '^[AP]\\.M\\.$') and not(@epub:type) and not(./ancestor::*[contains(@epub:type, 'title')])]")
		if nodes:
			messages.append(LintMessage("t-062", "Uppercased [text]a.m.[/] and [text]p.m.[/]", se.MESSAGE_TYPE_WARNING, filename, LintSubmessage.from_nodes(nodes)))

	# Check for some Latinisms that need italics according to the manual. We check ancestor-or-self in case the phrase is set in Roman because it's nested in a parent italic.
	# Exclude `toto` followed by `’` since `Toto` can be a name.
	# Exclude `<h#>` whose entire contents is a matched Latinism as we do not italicize those.
	# Ignore the ToC because we have different rules there.
	nodes = dom.xpath("/html/body//text()[re:test(., '\\b(a (priori|posteriori|fortiori)|(?<!reductio )(?<!reductiones )ad (hominem|absurdum|nauseam|infinitum|interim|valem)|in (extremis|loco|situ|vitro|absentia|camera|statu quo)|in toto[^’]|more suo|par excellence)\\b', 'i') and not(ancestor-or-self::*[@data-css-font-style='italic']) and not(parent::*[re:test(name(), '^h[1-6]$') and @xml:lang]) and not(ancestor::hgroup) and not(ancestor::nav[contains(@epub:type, 'toc')]) ]", str)
	if nodes:
		messages.append(LintMessage("t-063", "Non-English confusable phrase set without italics.", se.MESSAGE_TYPE_WARNING, filename, LintSubmessage.from_nodes(nodes)))

	# Check that all names are correctly titlecased. Ignore titles with `xml:lang` since non-English languages have different titlecasing rules, and ignore titles that have children elements, because `se.titlecase()` can't handle XML-like titles right now.
	# Ignore titles longer than 150 characters, as long titles are likely old-timey super-long titles that should be mostly sentence-cased.
	incorrectly_cased_titles: list[LintSubmessage] = []
	for node in dom.xpath("/html/body//*[contains(@epub:type, 'se:name') and not(contains(@epub:type, 'se:name.legal-case')) and not(@xml:lang) and not(./*) and string-length(.) <= 150]"):
		# Replace any space that is not a hair space or nbsp with a regular space.
		# Ignore this if we're in the colophon and we matched with `PAINTING`, because we'll also output m-036 to alert us of this missing variable.
		if se.formatting.titlecase(node.inner_text()) != regex.sub(fr"[^\S{se.HAIR_SPACE}{se.NO_BREAK_SPACE}]+", " ", node.inner_text()) and not (dom.xpath("/html/body//section[contains(@epub:type, 'colophon')]") and node.inner_text() == "PAINTING"):
			incorrectly_cased_titles.append(LintSubmessage(node.to_string(), node.sourceline))

	if incorrectly_cased_titles:
		messages.append(LintMessage("t-064", "Title not correctly titlecased. [hint]Hint: Non-English titles should have an [attr]@xml:lang[/] attribute as they have different titlecasing rules.[/hint]", se.MESSAGE_TYPE_WARNING, filename, incorrectly_cased_titles))

	# Check for headers ending in periods.
	# Allow periods at the end of headers that both start and end with double quotes; but headers that only end in double quotes probably don't need periods.
	nodes = dom.xpath("/html/body//*[re:test(name(), '^h[1-6]$') and not(contains(@epub:type, 'z3998:initialism')) and not((./node()[last()])[name() = 'abbr']) and (re:test(., '\\.$') or re:test(., '^[^“].+\\.”$'))]")
	if nodes:
		messages.append(LintMessage("t-065", "Header ending in a period.", se.MESSAGE_TYPE_WARNING, filename, LintSubmessage.from_nodes(nodes)))

	# Check for royal names whose roman numeral is preceded by `the`.
	nodes = dom.xpath("/html/body//span[contains(@epub:type, 'z3998:roman') and ./preceding-sibling::node()[1][re:test(., '[A-Z]\\w+ the $')]]/parent::*")
	if nodes:
		messages.append(LintMessage("t-066", "Regnal ordinal preceded by [text]the[/].", se.MESSAGE_TYPE_WARNING, filename, LintSubmessage.from_nodes(nodes)))

	# Check for plural graphemes without apostrophes.
	nodes = dom.xpath("/html/body//i[re:test(@epub:type, 'z3998:(grapheme|phoneme|morpheme)') and ./following-sibling::node()[1][starts-with(., 's')]]")
	if nodes:
		messages.append(LintMessage("t-067", "Plural [val]z3998:grapheme[/], [val]z3998:phoneme[/], or [val]z3998:morpheme[/] formed without apostrophe ([text]’[/]).", se.MESSAGE_TYPE_WARNING, filename, LintSubmessage.from_nodes(nodes)))

	# Find citations not offset by em dashes. We're only interested in `<cite>`s in endnotes that are directly followed by the backlink; ignore `<cite>`s starting with `Cf.` which means `Compare` and was often used to mean `see`.
	nodes = dom.xpath("/html/body//section[re:test(@epub:type, '\\bendnotes\\b')]/ol/li/p[last()]/cite[following-sibling::node()[normalize-space(.)][1][name() = 'a' and contains(@epub:type, 'backlink')] and re:test(., '^[^—]') and not(re:test(., '^(Cf\\.|\\()'))]")
	if nodes:
		messages.append(LintMessage("t-068", "Citation not offset with em dash.", se.MESSAGE_TYPE_WARNING, filename, LintSubmessage.from_nodes(nodes)))

	# Check for `<cite>` in `<header>`s that start with a leading em dash.
	nodes = dom.xpath("/html/body//*[contains(@epub:type, 'epigraph')]//cite[re:test(., '^—')]")
	if nodes:
		messages.append(LintMessage("t-069", "[xhtml]<cite>[/] in epigraph starting with an em dash.", se.MESSAGE_TYPE_WARNING, filename, LintSubmessage.from_nodes(nodes)))

	# Check for `<cite>` in `<header>`s that end with a period. Try to exclude `<abbr>`s that are last children.
	nodes = dom.xpath("/html/body//*[contains(@epub:type, 'epigraph')]//cite[re:test(., '\\.$') and not( (./node()[last()])[./descendant-or-self::abbr]) ]")
	if nodes:
		messages.append(LintMessage("t-070", "[xhtml]<cite>[/] in epigraph ending in a period.", se.MESSAGE_TYPE_WARNING, filename, LintSubmessage.from_nodes(nodes)))

	# If we have Greek text, try to normalize it.
	greek_transcription_errors: list[LintSubmessage] = []
	for node in dom.xpath("/html/body//*[@xml:lang='grc' or @xml:lang='el']"):
		node_text = node.inner_text()
		expected_text = se.typography.normalize_greek(node_text)
		if node_text != expected_text:
			greek_transcription_errors.append(LintSubmessage(f"Found: {node_text}\nExpected: {expected_text}", node.sourceline))

	if greek_transcription_errors:
		messages.append(LintMessage("t-073", "Possible transcription error in Greek. [hint]Hint: Use [command]se[/] [subcommand]unicode-names[/] to see differences in Unicode characters.[/hint]", se.MESSAGE_TYPE_WARNING, filename, greek_transcription_errors))

	# Check for hyphen-minus instead of non-breaking hyphen in sounds.
	# Ignore very long `<i>` as they are more likely to be a sentence containing a dash, than a sound.
	nodes = dom.xpath("/html/body//*[(name() = 'i' or name() = 'em') and not(@epub:type) and not(@xml:lang) and re:test(., '-[A-Za-z]-[A-Za-z]-')]")
	if nodes:
		messages.append(LintMessage("t-074", "Extended sound using hyphen-minus [text]-[/] instead of non-breaking hyphen [text]‑[/].", se.MESSAGE_TYPE_WARNING, filename, LintSubmessage.from_nodes(nodes)))

	# Check if we have a word accented with an acute accent instead of a grave accent in verse scansion.
	nodes = dom.xpath("/html/body//*[not(@xml:lang) and re:test(@epub:type, 'z3998:(poem|verse|hymn|song)')]//span[not(ancestor-or-self::*[not(name() = 'html') and @xml:lang]) and not(./span)]//text()[re:test(., '[A-Za-z][áéíóú][A-za-z]') and not(ancestor::i[@xml:lang])]", str)
	filtered_nodes: list[str] = []

	if nodes:
		# These words are English but have acute accents. Don't include the accent in this list because below we compare against the unaccented version.
		ignored_words = ["cafe", "cafes", "consomme", "debut", "menage", "puree", "regime", "regimes", "reveille", "reveilles"]

		# Initialize our dictionary.
		dictionary = se.spelling.initialize_dictionary()

		for node in nodes:
			# Extract each accented word, then compare against our dictionary.
			# If the word *is* in the dictionary, add it to the error list.
			# Words that *are not* in the dictionary are more likely to be proper names.
			# Note that this doesn't match word with two accent marks, like `résumé`. Such words are highly unlikely to have accents for scansion anyway.
			for word in regex.findall(r"[A-Za-z]+[áéíóú]+[A-za-z]+", node):
				unaccented_word = unidecode(word)
				if unaccented_word in dictionary and unaccented_word not in ignored_words:
					filtered_nodes.append(node)

	if filtered_nodes:
		messages.append(LintMessage("t-075", "Word in verse with acute accent for scansion instead of grave accent.", se.MESSAGE_TYPE_WARNING, filename, LintSubmessage.from_nodes(filtered_nodes)))

	# Check for graphemes or phonemes that are not italicized.
	nodes = dom.xpath("/html/body//text()[re:test(., '\\s[a-z]’s\\b') and not(contains(., 'p’s and q’s'))]", str)
	if nodes:
		messages.append(LintMessage("t-076", "Grapheme or phoneme not italicized. [hint]Hint: Dialect with missing letters should mark missing letters with [text]’[/].[/hint]", se.MESSAGE_TYPE_WARNING, filename, LintSubmessage.from_nodes(nodes)))

	nodes = dom.xpath("/html/body//text()[re:test(., '[:;!\\?\\.][“‘]')]", str)
	if nodes:
		messages.append(LintMessage("t-077", "Punctuation followed by opening quotation.", se.MESSAGE_TYPE_WARNING, filename, LintSubmessage.from_nodes(nodes)))

	# Check for newspaper names that should have either the capitalized word or the whole phrase in italics.
	# Ignore names followed by a capitalized word, which could be something like `the Times Building` or `the Times Square district`.
	# Don't inclue `Herald` or `Examiner` because they are also common titles.
	# Don't include `Post` because `the Post` usually means the post office or a station.
	nodes = dom.xpath("/html/body//text()[re:test(., '\\bthe (Times|Gazette|Observer|Dispatch)\\b(?! [A-Z][a-z]+)') and not(ancestor::*[@data-css-font-style='italic'])]", str)
	if nodes:
		messages.append(LintMessage("t-005", "Newspaper name not italicized.", se.MESSAGE_TYPE_WARNING, filename, LintSubmessage.from_nodes(nodes)))

	# Check for newspaper and magazine names that begin with "The".
	nodes = dom.xpath(r"//*[re:test(@epub:type, '(?:^|\s)se:name\.publication\.(newspaper|magazine)(?:\s|$)') and re:test(., '^The (Saturday|Sunday|Daily )?(Evening )?(Times|Post|Morning Post|Gazette|Tribune|Sun|Mail|Star|Observer)\b')]")
	if nodes:
		messages.append(LintMessage("t-079", "Newspaper or magazine name starting with [text]The[/]. [hint]Place [text]The[/] outside of italics and lowercase if appropriate.[/]", se.MESSAGE_TYPE_WARNING, filename, LintSubmessage.from_nodes(nodes)))

	return (messages, missing_files)

def _lint_xhtml_xhtml_checks(source_file: SourceFile, dom: EasyXmlTree) -> list[LintMessage]:
	"""
	Process XHTML checks on an `.xhtml` file.

	INPUTS
	source_file: The source file being checked.
	dom: The DOM of the file being checked.
	local_css_path: Path to `local.css` file.

	OUTPUTS
	A list of `LintMessage` objects.
	"""

	messages: list[LintMessage] = []
	filename = source_file.filename

	# Check for uppercase letters in IDs or classes.
	nodes = dom.xpath("//*[re:test(@id, '[A-Z]') or re:test(@class, '[A-Z]') or re:test(@epub:type, '[A-Z]')]")
	if nodes:
		messages.append(LintMessage("x-002", "Uppercase in attribute value. [hint]Hint: Attribute values must be all lowercase.[/hint]", se.MESSAGE_TYPE_ERROR, filename, LintSubmessage.from_node_tags(nodes)))

	nodes = dom.xpath("//*[re:test(@id, '^[0-9]+')]")
	if nodes:
		messages.append(LintMessage("x-007", "Illegal [attr]@id[/] attribute starting with a number.", se.MESSAGE_TYPE_ERROR, filename, LintSubmessage.from_node_tags(nodes)))

	# Check for double greater-than at the end of a closing tag.
	matches = source_file.findall(r"(>>|>&gt;)")
	if matches:
		messages.append(LintMessage("x-008", "Illegal stray ending [text]>[/].", se.MESSAGE_TYPE_WARNING, filename, LintSubmessage.from_matches(matches)))

	# Check for leading `0` in IDs (note: not the same as checking for IDs that start with an integer).
	# We only check for *leading* `0`s in numbers; this allows IDs like `wind-force-0` in the _Worst Journey in the World_ glossary.
	nodes = dom.xpath("//*[re:test(@id, '-0[0-9]')]")
	if nodes:
		messages.append(LintMessage("x-009", "Illegal leading 0 in [attr]@id[/] attribute.", se.MESSAGE_TYPE_ERROR, filename, LintSubmessage.from_node_tags(nodes)))

	# Check for elements in `<title>` tags.
	nodes = dom.xpath("/html/head/title/*")
	if nodes:
		messages.append(LintMessage("x-010", "Illegal element in [xhtml]<title>[/] element.", se.MESSAGE_TYPE_ERROR, filename, LintSubmessage.from_node_tags(nodes)))

	# Check for underscores in attributes, but not if the attribute is `href` (links often have underscores) or MathMl `alttext`, which can have underscores as part of math notation.
	nodes = dom.xpath("//@*[contains(., '_') and name() !='href' and name() !='alttext']/..")
	if nodes:
		messages.append(LintMessage("x-011", "Illegal underscore in attribute. [hint]Hint: Use dashes instead of underscores.[/hint]", se.MESSAGE_TYPE_ERROR, filename, LintSubmessage.from_node_tags(nodes)))

	# Check for style attributes.
	nodes = dom.xpath("/html/body//*[@style]")
	if nodes:
		messages.append(LintMessage("x-012", "Illegal [attr]@style[/] attribute. [hint]Hint: Don’t use inline styles; any element can be targeted with a thoughtful selector.[/hint]", se.MESSAGE_TYPE_ERROR, filename, LintSubmessage.from_node_tags(nodes)))

	# Check for illegal elements in `<head>`.
	nodes = dom.xpath("/html/head/*[not(self::title) and not(self::link[@rel='stylesheet'])]")
	if nodes:
		messages.append(LintMessage("x-015", "Illegal element in [xhtml]<head>[/]. [hint]Hint: Only [xhtml]<title>[/] and [xhtml]<link rel=\"stylesheet\">[/] are allowed.[/hint]", se.MESSAGE_TYPE_ERROR, filename, LintSubmessage.from_node_tags(nodes)))

	# Check for `xml:lang` attribute starting in uppercase.
	nodes = dom.xpath("//*[re:test(@xml:lang, '^[A-Z]')]")
	if nodes:
		messages.append(LintMessage("x-016", "[attr]@xml:lang[/] attribute with value starting in uppercase letter.", se.MESSAGE_TYPE_ERROR, filename, LintSubmessage.from_node_tags(nodes)))

	# Check for `id` attributes of numbered paragraphs (like `p-44`) that are used as refs in endnotes.
	# Make sure their number is actually their correct sequence number in the text.
	unexpected_ids = se.formatting.find_unexpected_ids(dom)
	if unexpected_ids:
		messages.append(LintMessage("x-019", "Unexpected value of [attr]@id[/] attribute.", se.MESSAGE_TYPE_ERROR, filename, [LintSubmessage(f"Found: {unexpected_id[0].get_attr("id")}\nExpected: {unexpected_id[1]}", unexpected_id[0].sourceline) for unexpected_id in unexpected_ids]))

	if filename.name not in ("titlepage.xhtml", "imprint.xhtml", "colophon.xhtml", "uncopyright.xhtml"):
		nodes = dom.xpath("/html/head/link[@href='../css/se.css']")
		if nodes:
			messages.append(LintMessage("x-020", "Link to [path]se.css[/] in [xhtml]<head>[/], but this file isn’t an S.E. boilerplate file.", se.MESSAGE_TYPE_ERROR, filename, LintSubmessage.from_node_tags(nodes)))

	# Check that all `<img>` elements have an `@id` attribute. If the `<img>` has a parent `<figure>`, then the `<figure>` should have the `@id`.
	nodes = dom.xpath("/html/body//figure[not(@id)]")
	if nodes:
		messages.append(LintMessage("x-021", "[xhtml]<figure>[/] element with no [attr]@id[/] attribute.", se.MESSAGE_TYPE_ERROR, filename, LintSubmessage.from_nodes(nodes)))

	return messages

def _lint_xhtml_typo_checks(source_file: SourceFile, dom: EasyXmlTree, special_file: str | None) -> list[LintMessage]:
	"""
	Process typo checks on an `.xhtml` file.

	INPUTS
	source_file: The source file being checked.
	dom: The DOM of the file being checked.
	special_file: A string containing the type of special file the current file is, if any.

	OUTPUTS
	A list of `LintMessage` objects.
	"""
	filename = source_file.filename

	messages: list[LintMessage] = []
	typos = []
	typo_matches: list[tuple[str, int]] = []

	if special_file != "titlepage":
		# Don't check the titlepage because it has a standard format and may raise false positives.
		typo_matches = source_file.findall(regex.compile(r"(?<!’)\b(and and|the the|if if|of of|or or|as as)\b(?![-’])", flags=regex.IGNORECASE))
		typo_matches += source_file.findall(r"\ba a\b(?!-)")

		if typo_matches:
			messages.append(LintMessage("y-001", "Possible typo: Doubled [text]a/the/and/of/or/as/if[/].", se.MESSAGE_TYPE_WARNING, filename, LintSubmessage.from_matches(typo_matches)))

	# Check for basic typo, but exclude MathML and endnotes. Some endnotes (like in _Ten Days that Shook the World_) may start with letters.
	dom_copy = deepcopy(dom)
	for node in dom_copy.xpath("//a[contains(@epub:type, 'noteref')] | //*[namespace-uri() = 'http://www.w3.org/1998/Math/MathML']"):
		node.remove()

	typos = dom_copy.xpath("/html/body//p[re:match(., '[a-z][;,][a-z]', 'i')]")
	if typos:
		messages.append(LintMessage("y-002", "Possible typo: Punctuation followed directly by a letter, without a space.", se.MESSAGE_TYPE_WARNING, filename, LintSubmessage.from_nodes(typos)))

	# Check for paragraphs ending in lowercase letters, excluding a number of instances where that might be valid.
	typos = dom.xpath("//p[re:test(., '[a-z]$') and not(@epub:type or @class) and not(following-sibling::*[1]/node()[1][contains(@epub:type, 'z3998:roman')] or following-sibling::*[1][re:test(., '^([0-9]|first|second|third|fourth|fifth|sixth|seventh|eight|ninth|tenth)', 'i')]) and not(following-sibling::*[1][name() = 'blockquote' or name() = 'figure' or name() = 'table' or name() = 'footer' or name() = 'ul' or name() = 'ol'] or ancestor::*[name() = 'blockquote' or name() = 'footer' or name() = 'header' or name() = 'table' or name() = 'li' or name() = 'figure' or name() = 'hgroup' or re:test(@epub:type, '(z3998:drama|dedication|halftitlepage)')])]")
	if typos:
		messages.append(LintMessage("y-003", "Possible typo: Paragraph missing ending punctuation.", se.MESSAGE_TYPE_WARNING, filename, LintSubmessage.from_nodes(typos)))

	typos = dom.xpath("//p[re:test(., '-[‘“]')]")
	if typos:
		messages.append(LintMessage("y-004", "Possible typo: Mis-curled quotation mark after dash.", se.MESSAGE_TYPE_WARNING, filename, LintSubmessage.from_nodes(typos)))

	# Check for commas or periods following exclamation or question marks. Exclude the colophon because we may have painting names with punctuation.
	if special_file != "colophon":
		typos = dom.xpath("//p[re:test(., '(?<!&amp)[!?:;][\\.,]([^”’]|$)')]")
		if typos:
			messages.append(LintMessage("y-005", "Possible typo: Punctuation followed by period or comma.", se.MESSAGE_TYPE_WARNING, filename, LintSubmessage.from_nodes(typos)))

	# Check for opening `‘` in quote that doesn't appear to have a matching `’`, ignoring contractions/elided words as false matches.
	typos = dom.xpath("/html/body//text()[re:match(., '“[^‘”]*‘[^“]+?”', 'g')/text()[not(re:test(., '’[^A-Za-z]'))]]", str)
	if typos:
		messages.append(LintMessage("y-006", "Possible typo: [text]‘[/] without matching [text]’[/]. [hint]Hint: [text]’[/] are used for elisions.[/hint]", se.MESSAGE_TYPE_WARNING, filename, LintSubmessage.from_nodes(typos)))

	# Try to find top-level `lsquo;` for example, `<p>“Bah!” he said to the ‘minister.’</p>`.
	# We can't do this on xpath because we can't iterate over the output of `re:replace()`.
	# A fully-featured solution would parse quotes to find balanced pairs. This quick-and-dirty solution takes the raw XHTML string, strips any seemingly-valid balanced pairs using regex, then searches for unmatched `‘`. If found, it returns the DOM node of the match; we can't return the actual string match because we stripped surrounding text.

	# Start by merging all `<p>` into single lines, including poetry, but exclude blockquotes as they have special quoting rules.
	temp_xhtml = ""
	dom_copy = deepcopy(dom)
	node_number = 0
	# Add IDs to the DOM so we can find the paragraphs after we run our regex.
	# Exclude paragraphs in blockquotes, which may have special quoting rules, and `continued` paragraphs, which may be continued dialog without an `“`.
	for node in dom_copy.xpath("/html/body//p[not(ancestor::blockquote) and not(contains(@class, 'continued'))]"):
		node.set_attr("id", "lint-" + str(node_number))
		temp_xhtml = temp_xhtml + f"<p id=\"lint-{node_number}\">" + regex.sub(r"\s+", " ", node.inner_text()) + "\n"
		node_number = node_number + 1

	replacement_count = 1
	while replacement_count > 0:
		# Remove all regular quotes. Run this in a loop because we may need to remove triple-nested quotes.
		(temp_xhtml, replacement_count) = regex.subn(r"“[^“]+?”", " ", temp_xhtml) # Remove all regular quotes.

	# Remove contractions to reduce `’` for next regex.
	temp_xhtml = regex.sub(r"[\p{Letter}]’[\p{Letter}]", " ", temp_xhtml)

	# Remove all runs of `“` that are likely to spill to the next `<p>`.
	replacement_count = 1
	while replacement_count > 0:
		(temp_xhtml, replacement_count) = regex.subn(r"“[^“”]+?$", " ", temp_xhtml)

	# Match problem `‘` using regex, and if found, get the actual node text from the DOM to return.
	typo_messages: list[LintSubmessage] = []
	for match in regex.findall(r"""<p id="lint-([0-9]+?)">.*‘[\p{Letter}\s]""", temp_xhtml):
		for node in dom_copy.xpath(f"/html/body//p[@id='lint-{match}' and re:test(., '‘[A-Za-z\\s]')]"):
			typo_messages.append(LintSubmessage(node.inner_text(), node.sourceline))

	if typo_messages:
		messages.append(LintMessage("y-007", "Possible typo: [text]‘[/] not within [text]“[/]. [hint]Hint: Should [text]‘[/] be replaced with [text]“[/]? Is there a missing closing quote? Is this a nested quote that should be preceded by [text]“[/]? Are quotes in close proximity correctly closed?[/hint]", se.MESSAGE_TYPE_WARNING, filename, typo_messages))

	# Check for single quotes when there should be double quotes in an interjection in dialog.
	typos = dom.xpath("//p[re:test(., '“[^”]+?’⁠—[^”]+?—“')]")
	if typos:
		messages.append(LintMessage("y-008", "Possible typo: Dialog interrupted by interjection but with incorrect closing quote.", se.MESSAGE_TYPE_WARNING, filename, LintSubmessage.from_nodes(typos)))

	# Check for dialog starting with a lowercase letter. Only check the first child text node of `<p>`, because other first children might be valid lowercase, like `<m:math>` or `<b>`; exclude `<p>` inside or preceded by `<blockquote>`; and exclude `<p>` inside endnotes, as definitions may start with lowercase letters.
	typos = dom.xpath("/html/body//p[not(ancestor::blockquote or ancestor::li/parent::ol/parent::section[re:test(@epub:type, '\\bendnotes\\b')]) and not(preceding-sibling::*[1][name()='blockquote'])][re:test(./node()[1], '^“[a-z]')]")
	if typos:
		messages.append(LintMessage("y-009", "Possible typo: Dialog begins with lowercase letter.", se.MESSAGE_TYPE_WARNING, filename, LintSubmessage.from_nodes(typos)))

	typos = dom.xpath("//p[not(ancestor::blockquote) and not(following-sibling::*[1][name() = 'blockquote' or contains(@class, 'continued')]) and (re:test(., ',”$') or re:test(., ',” (And|It|Or)\\b'))]")
	if typos:
		messages.append(LintMessage("y-010", "Possible typo: Comma ending dialogue.", se.MESSAGE_TYPE_WARNING, filename, LintSubmessage.from_nodes(typos)))

	typos = dom.xpath("/html/body//p[re:test(., '’{2,}')]")
	if typos:
		messages.append(LintMessage("y-011", "Possible typo: Two or more [text]’[/] in a row.", se.MESSAGE_TYPE_WARNING, filename, LintSubmessage.from_nodes(typos)))

	typos = dom.xpath("/html/body//p[re:test(., '”[A-Za-z]')]")
	if typos:
		messages.append(LintMessage("y-012", "Possible typo: [text]”[/] directly followed by letter.", se.MESSAGE_TYPE_WARNING, filename, LintSubmessage.from_nodes(typos)))

	# Check for comma/period outside rsquo; ensure no rsquo following the punctuation to exclude elided false positives, e.g. ‘That was somethin’.’.
	typos = dom.xpath("/html/body//p[re:test(., '‘[^”’]+?’[\\.,](?!⁠? ⁠?…)(?![^‘]*’)')]")
	if typos:
		messages.append(LintMessage("y-013", "Possible typo: Punctuation not within [text]’[/].", se.MESSAGE_TYPE_WARNING, filename, LintSubmessage.from_nodes(typos)))

	# Check for period before dialog tag; try to exclude abbrevations that close a quotation, like `“<abbr>Mr.</abbr>”`.
	typos = dom.xpath("/html/body//p[(re:test(., '\\.”\\s[a-z\\s]*?(\\bsaid|[a-z]+ed\\b)') or re:test(., '\\.”\\s(s?he|they?|we|and)\\b')) and not(.//abbr[following-sibling::node()[re:test(., '^”')]])]")
	if typos:
		messages.append(LintMessage("y-014", "Possible typo: Unexpected [text].[/] at the end of quotation. [hint]Hint: If a dialog tag follows, should this be [text],[/]?[/hint]", se.MESSAGE_TYPE_WARNING, filename, LintSubmessage.from_nodes(typos)))

	# Check for some common OCR misspellings.
	typos = source_file.findall(r"\bbad (?:been|seen)\b|\scf\s")
	if typos:
		messages.append(LintMessage("y-015", "Possible typo: Misspelled word.", se.MESSAGE_TYPE_WARNING, filename, LintSubmessage.from_matches(typos)))

	# Check for two periods in a row, almost always a typo for one period or a `hellip`.
	typos = dom.xpath("/html/body//p[re:test(., '[^\\.]\\.\\.[^\\.]')]")
	if typos:
		messages.append(LintMessage("y-016", "Possible typo: Consecutive periods ([text]..[/]).", se.MESSAGE_TYPE_WARNING, filename, LintSubmessage.from_nodes(typos)))

	# Check for `ldquo` followed by space.
	typos = dom.xpath("/html/body//p[re:test(., '“\\s+[^‘’ʻ]')]")
	if typos:
		messages.append(LintMessage("y-017", "Possible typo: [text]“[/] followed by space.", se.MESSAGE_TYPE_WARNING, filename, LintSubmessage.from_nodes(typos)))

	# Check for `lsquo` followed by space.
	typos = dom.xpath("/html/body//p[re:test(., '‘\\s+[^“’]')]")
	if typos:
		messages.append(LintMessage("y-018", "Possible typo: [text]‘[/] followed by space.", se.MESSAGE_TYPE_WARNING, filename, LintSubmessage.from_nodes(typos)))

	# Check for closing `rdquo` without opening `ldquo`.
	# Exclude `<td>` and `<th>` in case rdquo means `ditto mark`; exclude noterefs, which may interfere with this test.
	# The second regex attempts to filter out nested quotations.
	# Union those results with `<p>` elements that have an ending closing quote but no opening quote; but exclude `<p>`s that are preceded by a `<blockquote>`, or that have a `<blockquote>` ancestor, because that may indicate that the opening quote is elsewhere in the quotation.
	typos = dom.xpath("""
		/html/body//text()[re:test(., '”[^“‘]+?”') and not(re:test(., '(?:[.!?;…—]|”\\s)’\\s')) and not(ancestor-or-self::td or ancestor-or-self::th or ancestor-or-self::a[contains(@epub:type, 'noteref')])]
		|
		/html/body//p[re:test(., '^[^“]+”') and not(./preceding-sibling::*[1][name() = 'blockquote']) and not(./ancestor::*[re:test(@epub:type, 'z3998:(poem|verse|song|hymn)')]) and not(./ancestor::blockquote)]/text()
		""", str)

	if typos:
		messages.append(LintMessage("y-019", "Possible typo: [text]”[/] without opening [text]“[/].", se.MESSAGE_TYPE_WARNING, filename, LintSubmessage.from_nodes(typos)))

	# Check for `,.`.
	typos = dom.xpath("/html/body//p[re:test(., ',\\.')]")
	if typos:
		messages.append(LintMessage("y-020", "Possible typo: Consecutive comma-period ([text],.[/]).", se.MESSAGE_TYPE_WARNING, filename, LintSubmessage.from_nodes(typos)))

	typos = dom.xpath("/html/body//p[re:test(., '“[^‘”]+’$')]")
	if typos:
		messages.append(LintMessage("y-021", "Possible typo: Closing [text]’[/] without opening [text]‘[/].", se.MESSAGE_TYPE_WARNING, filename, LintSubmessage.from_nodes(typos)))

	# Check for a paragraph consisting entirely of two quotations.
	typos = dom.xpath("/html/body//p[re:test(., '^“[^”]+?”\\s“[^”]+?”$')]")
	if typos:
		messages.append(LintMessage("y-022", "Possible typo: Consecutive quotations without intervening text, e.g. [text]“…” “…”[/].", se.MESSAGE_TYPE_WARNING, filename, LintSubmessage.from_nodes(typos)))

	# Check for question marks within words.
	# Check for at least two letters following the question mark to ensure we matched a word-like thing, and not an endnote startin with a letter like <https://standardebooks.org/ebooks/john-reed/ten-days-that-shook-the-world>.
	typos = dom.xpath("/html/body//p[re:test(., '[a-z]\\?[a-z]{2,}', 'i')]")
	if typos:
		messages.append(LintMessage("y-023", "Possible typo: Question mark within words.", se.MESSAGE_TYPE_WARNING, filename, LintSubmessage.from_nodes(typos)))

	# Check for dashes instead of em dashes.
	typos = dom.xpath("/html/body//p[re:test(., '\\s[a-z]+-(the|there|is|and|or|they|when)\\s')]")
	if typos:
		messages.append(LintMessage("y-024", "Possible typo: Dash before [text]the/there/is/and/or/they/when[/] probably should be em dash.", se.MESSAGE_TYPE_WARNING, filename, LintSubmessage.from_nodes(typos)))

	# Check for letter/comma/quote mark/letter with no intervening space (`rdquo` is already handled by `y-012`).
	typos = dom.xpath("/html/body//p[re:test(., '[a-z],[“‘’][a-z]', 'i')]")
	if typos:
		messages.append(LintMessage("y-025", "Possible typo: Letter/comma/quote mark/letter with no intervening space.", se.MESSAGE_TYPE_WARNING, filename, LintSubmessage.from_nodes(typos)))

	# Check for punctuation missing before conjunctions. Ignore `<p>` with an `<i>` child starting in a conjunction, as those are probably book titles or non-English languages.
	typos = dom.xpath(f"/html/body//p[not(parent::hgroup) and re:test(., '\\b[a-z]+\\s(But|And|For|Nor|Yet|Or)\\b[^’\\.\\?\\-{se.WORD_JOINER}]') and not(./*[(name()='i' or name()='q') and re:test(., '^(But|And|For|Nor|Yet|Or)\\b')])]")
	if typos:
		messages.append(LintMessage("y-026", "Possible typo: No punctuation before conjunction [text]But/And/For/Nor/Yet/Or[/].", se.MESSAGE_TYPE_WARNING, filename, LintSubmessage.from_nodes(typos)))

	# Check for extra closing single quote at the end of dialog.
	typos = dom.xpath("/html/body//p[re:test(., '^“[^‘]+”\\s*’$')]")
	if typos:
		messages.append(LintMessage("y-027", "Possible typo: Extra [text]’[/] at end of paragraph.", se.MESSAGE_TYPE_WARNING, filename, LintSubmessage.from_nodes(typos)))

	# Check for `<abbr>` preceded or followed by text. Ignore plurals (e.g. `TVs`) and compass directions followed by `ly`, like `S.S.W.ly`.
	typos = dom.xpath("/html/body//abbr[(preceding-sibling::node()[1])[re:test(., '[A-Za-z]$')] or (following-sibling::node()[1])[re:test(., '^[A-Za-z](?<!s\\b)') and not((./preceding-sibling::abbr[1])[contains(@epub:type, 'se:compass')] and re:test(., '^ly\\b'))]]")
	if typos:
		messages.append(LintMessage("y-028", "Possible typo: [xhtml]<abbr>[/] directly preceded or followed by letter.", se.MESSAGE_TYPE_WARNING, filename, LintSubmessage.from_nodes(typos)))

	# Check for misapplied italics. Ignore `s` because the plural is too common. `<i>` with `epub:type` is handled by `y-032`.
	typos = dom.xpath("/html/body//*[(name() = 'em' or (name() = 'i' and not(@epub:type))) and ./following-sibling::node()[1][re:test(., '^[a-z]\\b', 'i') and not(re:test(., '^s\\b'))]]")
	if typos:
		messages.append(LintMessage("y-029", "Possible typo: Italics followed by a letter.", se.MESSAGE_TYPE_WARNING, filename, LintSubmessage.from_nodes(typos)))

	# Check for lowercase letters starting quotations after a preceding period.
	typos = dom.xpath("/html/body//p/child::text()[re:test(., '\\.\\s[‘“][a-z]')]", str)
	if typos:
		messages.append(LintMessage("y-030", "Possible typo: Lowercase quotation following a period. [hint]Hint: Check either that the period should be a comma, or that the quotation should start with a capital.[/hint]", se.MESSAGE_TYPE_WARNING, filename, LintSubmessage.from_nodes(typos)))

	# Check for missing punctuation in continued quotations, like `” said Bob “`.
	nodes = dom.xpath("/html/body//p[re:test(., '”\\s(?:said|[A-Za-z]{2,}ed)\\s[A-Za-z]+?(?<!\\bthe)(?<!\\bto)(?<!\\bwith)(?<!\\bfrom)(?<!\\ba\\b)(?<!\\bis)\\s“') or re:test(., '[^.?!]”\\s(he\\b|she\\b|I\\b|[A-Z][a-z]+?)\\s(?:said|[A-Za-z]{2,}ed)\\s“') or re:test(., ',” (?:said|[A-Za-z]{2,}ed) [A-Za-z]+? [A-Za-z]+?ly “') or re:test(., '[a-z]” said s?he[,\\.;]')]")
	if nodes:
		messages.append(LintMessage("y-031", "Possible typo: Dialog tag missing punctuation.", se.MESSAGE_TYPE_WARNING, filename, LintSubmessage.from_nodes(nodes)))

	# Check for italics having epub:type that run in to preceding or following characters. Ignore things like `<i>Newspaper</i>s`.
	nodes = dom.xpath("/html/body//i[@epub:type and ( (following-sibling::node()[1][re:test(., '^[a-z]', 'i') and not(re:test(., '^(s|es|er)\\b'))]) or preceding-sibling::node()[1][re:test(., '[a-z]$')]) ]")
	if nodes:
		messages.append(LintMessage("y-032", "Possible typo: Italics running into preceding or following characters.", se.MESSAGE_TYPE_WARNING, filename, LintSubmessage.from_nodes(nodes)))

	# Check for three-em-dashes not preceded by a space.
	nodes = dom.xpath(f"/html/body//p[re:test(., '[^>“(\\s{se.WORD_JOINER}]{se.WORD_JOINER}?⸻')]")
	if nodes:
		messages.append(LintMessage("y-033", "Possible typo: Three-em-dash obscuring an entire word, but not preceded by a space.", se.MESSAGE_TYPE_WARNING, filename, LintSubmessage.from_nodes(nodes)))

	# Check for no space after periods. Exclude `<a>` elements and MathML because periods are commin in URLs/math.
	# Exclude some common non-abbreviations, and don't match if the paragraph contains phonemes or graphemes as it's likely we're spelling something.
	nodes = dom.xpath("/html/body//text()[re:test(., '[a-z]{1,}\\.[a-z]{1,}', 'i') and not(re:test(., 'A.B.C.|X.Y.Z.') or ancestor::abbr or ancestor::m:math or ancestor::a or ancestor::*[re:test(@epub:type, 'grapheme|phoneme')])]", str)
	if nodes:
		messages.append(LintMessage("y-034", "Possible typo: [text].[/] embedded in word. [hint]Hint: Abbreviations must be in an [xhtml]<abbr>[/] element.[/hint]", se.MESSAGE_TYPE_WARNING, filename, LintSubmessage.from_nodes(nodes)))

	# Exclude nodes that have `@xml:lang` or are graphemes, phonemes, or roman numerals.
	nodes = dom.xpath("/html/body//*[re:test(., '\\s[b-xz]\\s') and not(ancestor-or-self::*[re:test(@xml:lang, '^(?!en-).')]) and not(descendant::*[re:test(., '\\b[b-xz]\\b')]) and not(descendant::i[re:test(@epub:type, 'z3998:(grapheme|phoneme|roman)')])]")
	if nodes:
		messages.append(LintMessage("y-035", "Possible typo: Single letter. [hint]Hint: Does this need [val]z3998:grapheme[/] or [val]z3998:phoneme[/] or [attr]@xml:lang[/] semantics? Is this dialect requiring [text]’[/] to signify an elided letter?[/hint]", se.MESSAGE_TYPE_WARNING, filename, LintSubmessage.from_nodes(nodes)))

	nodes = dom.xpath("/html/body//p[re:test(., '^[^‘]+[^A-Z][\\!\\.\\,\\?\\:\\;]’') and not(.//abbr[following-sibling::text()[re:test(., '^’')]]) and not(./ancestor-or-self::blockquote[re:test(., '‘')]) and not(contains(@class, 'continued') and ./preceding-sibling::*[1][contains(., '‘')])]")
	if nodes:
		messages.append(LintMessage("y-036", "Possible typo: [text]’[/] after punctuation, but no [text]‘[/]. [hint]Hints: Is [text]‘[/] missing or mis-curled? [text]’[/] that elides a word is placed before punctuation.[/hint]", se.MESSAGE_TYPE_WARNING, filename, LintSubmessage.from_nodes(nodes)))

	# Check for closing dialog without comma.
	# Exclude `is said` as that's usually not indicative of dialog.
	line_matches = source_file.findall(r"“[\p{Uppercase_letter}][^”]{20,}[\p{Lowercase_letter}]” (s?he (said|[\p{Lowercase_letter}]{2,}ed)|(said|[\p{Lowercase_letter}]{2,}ed) [\p{Uppercase_letter}][\p{Lowercase_letter}]+)")
	if line_matches:
		messages.append(LintMessage("y-037", "Possible typo: Dialog without ending comma.", se.MESSAGE_TYPE_WARNING, filename, LintSubmessage.from_matches(line_matches)))

	nodes = dom.xpath("/html/body//text()[re:test(., '[^<][!?:;]-')]", str)
	if nodes:
		messages.append(LintMessage("y-038", "Possible typo: Dash after punctuation.", se.MESSAGE_TYPE_WARNING, filename, LintSubmessage.from_nodes(nodes)))

	return messages

def _lint_image_metadata_checks(self: 'SeEpub', has_images: bool) -> list[LintMessage]:
	"""
	Process metadata checks on an image file

	INPUTS
	self
	has_images: Flag indicating whether the ebook has images.

	OUTPUTS
	A list of `LintMessage` objects.
	"""

	messages: list[LintMessage] = []

	# Check for some accessibility metadata regarding images.
	visual_accessmode = self.metadata_dom.xpath("/package/metadata/meta[@property='schema:accessMode' and text() = 'visual']")
	has_visual_accessmode = len(visual_accessmode) > 0
	has_accessibility_feature_alt = len(self.metadata_dom.xpath("/package/metadata/meta[@property='schema:accessibilityFeature' and text() = 'alternativeText']")) > 0
	has_wat_role = len(self.metadata_dom.xpath("/package/metadata/meta[(@property='role') and text() = 'wat']")) > 0

	if has_images:
		if not has_visual_accessmode:
			messages.append(LintMessage("m-028", "Images found in ebook, but no [val]schema:accessMode[/] property set to [val]visual[/] in metadata.", se.MESSAGE_TYPE_ERROR, self.metadata_file_path))

		if not has_accessibility_feature_alt:
			messages.append(LintMessage("m-029", "Images found in ebook, but no [val]schema:accessibilityFeature[/] property set to [val]alternativeText[/] in metadata.", se.MESSAGE_TYPE_ERROR, self.metadata_file_path))

		if not has_wat_role:
			messages.append(LintMessage("m-040", "Images found in ebook, but no [attr]@role[/] property set to [val]wat[/] in metadata for the writer of the alt text.", se.MESSAGE_TYPE_ERROR, self.metadata_file_path))

	if not has_images:
		if has_visual_accessmode:
			messages.append(LintMessage("m-038", "[val]schema:accessMode[/] property set to [val]visual[/], but no images in ebook.", se.MESSAGE_TYPE_ERROR, self.metadata_file_path, LintSubmessage.from_nodes(visual_accessmode)))

	return messages

def _lint_process_ignore_file(self: 'SeEpub', lint_ignore_dom: EasyXmlTree | None, allowed_messages: list[str] | None, messages: list[LintMessage]) -> list[LintMessage]:
	"""
	Given a DOM of a lint ignore file, remove any ignored `LintMessage`s from the list of passed `LintMessage`s.

	INPUTS
	self
	lint_ignore_dom: A DOM for the lint ignore file, or `None` to skip the check.
	allowed_messages: A list of messages from the lint ignore file to allow for this run.
	messages: The list of `LintMessage`s that have been generated so far.

	OUTPUTS
	The original `messages` parameter, but with any ignored `LintMessage` removed.
	"""

	# This is a dict with where keys are the path and values are a list of code dicts.
	# Each code dict has a key "code" which is XML element containing the code, and a key "used" which is a bool indicating whether or not the code has actually been caught in the linting run.
	ignored_codes: dict[str, list[IgnoreItem]] = defaultdict(list)
	allowed_messages = allowed_messages or []
	lint_ignore_path = self.path / "se-lint-ignore.xml"

	# First, check if we have an `se-lint-ignore.xml` file in the ebook root. If so, parse it. For an example `se-lint-ignore.xml` file, see <semos://1.0.0/2.3>.
	if lint_ignore_dom:
		nodes = lint_ignore_dom.xpath("./file[@path=(preceding-sibling::file/@path) or @path=(following-sibling::file/@path)]")
		if nodes:
			messages.append(LintMessage("m-039", "[xml]<file>[/] element with duplicate [attr]@path[/] attribute value.", se.MESSAGE_TYPE_ERROR, lint_ignore_path, LintSubmessage.from_node_tags(nodes)))

		nodes = lint_ignore_dom.xpath("./file/ignore[./line and (@code = (preceding-sibling::ignore[not(./line)]/@code) or @code = (following-sibling::ignore[not(./line)]/@code))]")
		if nodes:
			messages.append(LintMessage("m-088", "[xhtml]<ignore>[/] element ignores a specific line, but a sibling [xhtml]<ignore>[/] element ignores the entire file.", se.MESSAGE_TYPE_ERROR, lint_ignore_path, LintSubmessage.from_node_tags(nodes)))

		nodes = lint_ignore_dom.xpath("./file[re:test(@path, '[\\*\\?\\!\\[\\]]') and ./ignore/line]")
		if nodes:
			messages.append(LintMessage("m-046", "[xml]<file>[/] element contains wildcard, but [xml]<ignore>[/] child specifies a line number.", se.MESSAGE_TYPE_ERROR, lint_ignore_path, LintSubmessage.from_node_tags(nodes)))

		nodes = lint_ignore_dom.xpath("./file/ignore[./line[text() = preceding-sibling::line/text() or text() = following-sibling::line/text()]]")
		if nodes:
			messages.append(LintMessage("m-089", "Ignore rule ignores the same line more than once.", se.MESSAGE_TYPE_ERROR, lint_ignore_path, LintSubmessage.from_node_tags(nodes)))

		ignores_with_illegal_paths: list[EasyXmlElement] = []

		for element in lint_ignore_dom.xpath("/se-lint-ignore/file"):
			path = element.get_attr("path")

			if path == "*":
				ignores_with_illegal_paths.append(element)

			ignore: EasyXmlElement
			for ignore in element.xpath("./ignore"):
				code = ignore.get_attr("code")

				if code not in allowed_messages:
					lines = ignore.xpath("./line")
					if lines:
						for line in lines:
							line_number = int(line.text)
							ignored_codes[path].append(IgnoreItem(ignore_element=ignore, used=False, line=line_number))
					else:
						ignored_codes[path].append(IgnoreItem(ignore_element=ignore, used=False, line=None))

		if ignores_with_illegal_paths:
			messages.append(LintMessage("m-047", "Illegal path. [hint]Hint: Ignoring [path]*[/] is too general; target specific files.[/hint]", se.MESSAGE_TYPE_WARNING, lint_ignore_path, LintSubmessage.from_node_tags(ignores_with_illegal_paths)))

	# Done parsing ignore list.

	# Now that we have our lint messages, we filter out ones that we've ignored.
	if ignored_codes:
		# Iterate over a copy of messages, so that we can remove from them while iterating.
		for message in messages[:]:
			for path, codes in ignored_codes.items():
				for code in codes:
					if fnmatch.fnmatch(str(message.filename.name) if message.filename else "", path) and message.code == code.ignore_element.get_attr("code"):
						if code.line and message.submessages:
							# If we're ignoring a specific line, check submessages.
							for submessage in message.submessages[:]:
								if code.line == submessage.line_num:
									try:
										message.submessages.remove(submessage)
										# If this operation removed message's last submessage, remove the message itself entirely.
										if not message.submessages:
											messages.remove(message)
										code.used = True
									except ValueError:
										# This gets raised if the message has already been removed by a previous rule.
										# For example, `chapter-*.xhtml` gets `t-001` removed, then subsequently `*.xhtml` gets `t-001` removed.
										pass
						else:
							# We're ignoring the entire file.
							try:
								messages.remove(message)
								code.used = True
							except ValueError:
								# This gets raised if the message has already been removed by a previous rule.
								# For example, `chapter-*.xhtml` gets `t-001` removed, then subsequently `*.xhtml` gets `t-001` removed.
								pass

		# Check for unused ignore rules.
		unused_codes: list[EasyXmlElement] = []
		for path, codes in ignored_codes.items():
			for code in codes:
				if not code.used:
					error_message = path

					if code.line:
						error_message += f" line {code.line}"

					error_message += f": {code.ignore_element.get_attr("code")}"

					# Make a clone of the node to set its text, because we may two unused items in the same file but on a different line.
					node = deepcopy(code.ignore_element)
					node.set_text(error_message)
					unused_codes.append(node)

		if unused_codes:
			messages.append(LintMessage("m-048", "Unused ignore rule.", se.MESSAGE_TYPE_ERROR, lint_ignore_path, LintSubmessage.from_node_text(unused_codes)))

	return messages


def lint(self: 'SeEpub', skip_lint_ignore: bool, allowed_messages: list[str] | None = None) -> list[LintMessage]:
	"""
	Check this ebook for some common SE style errors.

	INPUTS
	self
	skip_lint_ignore: Flag indicating whether ignore file should be used.
	allowed_messages: Optional list of messages from lint ignore file to allow this run.

	OUTPUTS
	A list of `LintMessage` objects.
	"""

	local_css_path = self.content_path / "css/local.css"
	messages: list[LintMessage] = []
	typography_messages: list[LintMessage] = []
	cover_svg_title = ""
	titlepage_svg_title = ""
	xhtml_css_classes: dict[str, list[tuple[Path, EasyXmlElement]]] = defaultdict(list)
	headings: list[tuple[str, str]] = []
	unused_selectors: list[str] = []
	unused_id_attrs: list[tuple[Path, list[EasyXmlElement]]] = []
	abbr_elements_requiring_css: list[EasyXmlElement] = []
	unused_glossary_entries: list[EasyXmlElement] = []
	short_story_count = 0
	is_drama = bool(self.metadata_dom.xpath("//meta[@property='schema:genre' and text() = 'Drama']"))
	missing_styles: list[EasyXmlElement] = []
	directories_not_url_safe: list[Path] = []
	files_not_url_safe: list[Path] = []
	files_not_matching_templates: list[Path] = []
	id_nodes: dict[str, list[tuple[Path, EasyXmlElement]]] = defaultdict(list)
	does_ebook_look_like_collection = False
	local_css = {
		"has_poem_style": False,
		"has_verse_style": False,
		"has_song_style": False,
		"has_hymn_style": False,
		"has_lyrics_style": False,
		"has_elision_style": False,
		"has_dedication_style": False,
		"has_epigraph_style": False
	}
	ebook_flags = {
		"has_cover_source": False,
		"has_drama_table": False,
		"has_frontmatter": False,
		"has_glossary_search_key_map": False,
		"has_halftitle": False,
		"has_subtitle": bool(self.metadata_dom.xpath("/package/metadata/meta[@property='title-type' and text()='subtitle']")),
		"has_images": False,
		"has_multiple_transcriptions": False,
		"has_multiple_page_scans": False,
		"has_other_sources": False,
		"has_mathml": False
	}

	# Before we begin, validate the `se-lint-ignore.xml` file, if it exists.
	lint_ignore_path = self.path / "se-lint-ignore.xml"
	lint_ignore_dom = None
	if not skip_lint_ignore and lint_ignore_path.exists():
		with importlib.resources.as_file(importlib.resources.files("se.data").joinpath("se-lint-ignore.rng")) as rng_path:
			with open(rng_path, "rb") as file:
				se.read_utf8(file)
				file.seek(0)
				relaxng = etree.RelaxNG(etree.parse(file))

			try:
				with open(lint_ignore_path, "rb") as file:
					lint_ignore_xml = se.read_utf8(file)
					file.seek(0)
					dom = etree.parse(file)
				relaxng.assertValid(dom)
				# Parse the original bytes so source line numbers include the XML declaration.
				lint_ignore_dom = EasyXmlTree(lint_ignore_xml)
			except se.InvalidEncodingException:
				raise
			except Exception as ex:
				raise se.InvalidFileException(f"[path][link=file://{lint_ignore_path.resolve()}]se-lint-ignore.xml[/][/] is invalid: {ex}")

	# Cache the browser default stylesheet for later use.
	with importlib.resources.files("se.data").joinpath("browser.css").open("r", encoding="utf-8") as css:
		self._file_cache["default"] = se.read_utf8(css) # type: ignore # pylint: disable=protected-access

	# Check that the spine has all the expected files in the book.
	missing_spine_files = files_not_in_spine(self)
	if missing_spine_files:
		for missing_spine_file in missing_spine_files:
			messages.append(LintMessage("f-007", "File not listed in [xml]<spine>[/].", se.MESSAGE_TYPE_ERROR, missing_spine_file))

	# Check that the manifest mentions all files in the book.
	for missing_manifest_file in _files_not_in_manifest(self):
		messages.append(LintMessage("f-005", "File not listed in manifest.", se.MESSAGE_TYPE_ERROR, missing_manifest_file))

	# Get the ebook language for later use.
	try:
		language = self.metadata_dom.xpath("/package/metadata/dc:language")[0].text
	except se.InvalidXmlException as ex:
		raise ex
	except Exception as ex:
		raise se.InvalidSeEbookException(f"Missing [xml]<dc:language>[/] element in [path][link=file://{self.metadata_file_path}]{self.metadata_file_path.name}[/][/].") from ex

	# Check `local.css` for various items, for later use.
	try:
		self.local_css = self.get_file(local_css_path)

		css_source_file = SourceFile(local_css_path, self.local_css)
	except se.InvalidEncodingException:
		raise
	except Exception as ex:
		raise se.InvalidSeEbookException(f"Couldn’t open [path]{local_css_path}[/].") from ex

	# `cssutils` prints warnings/errors to stdout by default, so shut it up here.
	cssutils.log.enabled = False

	# Get the CSS rules and selectors from helper function.
	local_css_rules, duplicate_selectors = _get_selectors_and_rules(self)

	if duplicate_selectors:
		matches = []
		for selector in duplicate_selectors:
			matches += css_source_file.find_selector(selector)

		messages.append(LintMessage("c-009", "Duplicate CSS selectors. [hint]Hint: Duplicates are only acceptable if overriding S.E. base styles.[/hint]", se.MESSAGE_TYPE_WARNING, local_css_path, LintSubmessage.from_matches(matches, formatting_tag="css-selector")))

	# Store a list of CSS selectors, and duplicate it into a list of unused selectors, for later checks.
	# We use a regex to remove pseudo-elements like `::before`, because we want the *selectors* to see if they're unused.
	local_css_selectors = [regex.sub(r"::[\p{Lowercase_Letter}\-]+", "", selector) for selector in local_css_rules]
	unused_selectors = local_css_selectors.copy()

	# Iterate over rules to do some other checks.
	abbr_with_whitespace: list[str] = []
	for selector, rules in local_css_rules.items():
		if "z3998:poem" in selector:
			local_css["has_poem_style"] = True

		if "z3998:verse" in selector:
			local_css["has_verse_style"] = True

		if "z3998:song" in selector:
			local_css["has_song_style"] = True

		if "z3998:hymn" in selector:
			local_css["has_hymn_style"] = True

		if "z3998:lyrics" in selector:
			local_css["has_lyrics_style"] = True

		if "span.elision" in selector:
			local_css["has_elision_style"] = True

		if "dedication" in selector:
			local_css["has_dedication_style"] = True

		if "epigraph" in selector:
			local_css["has_epigraph_style"] = True

		if "abbr" in selector and "nowrap" in rules:
			abbr_with_whitespace.append(selector)

	messages += _lint_css_checks(self, local_css_path, abbr_with_whitespace)

	missing_files = []
	if self.is_se_ebook:
		root_files = os.listdir(self.path)
		expected_root_files = ["images", "src", "LICENSE.md"]
		illegal_files = [root_file for root_file in root_files if root_file not in expected_root_files and root_file != "se-lint-ignore.xml" and root_file != "production-notes.md"] # `se-lint-ignore.xml` and `production-notes.md` are optional
		missing_files = [expected_root_file for expected_root_file in expected_root_files if expected_root_file not in root_files and expected_root_file != "LICENSE.md"] # We add more to this later on. `LICENSE.md` gets checked later on, so we don't want to add it twice.

		# If we have illegal files, check if they are tracked in Git.
		# If they are, then they're still illegal.
		# If not, ignore them for linting purposes.
		if illegal_files:
			try:
				illegal_files = self.repo.git.ls_files(illegal_files).split("\n")
				if illegal_files and illegal_files[0] == "":
					illegal_files = []
			except Exception:
				# If we can't initialize Git, then just pass through the list of illegal files.
				pass

		for illegal_file in illegal_files:
			messages.append(LintMessage("f-001", "Illegal file or directory.", se.MESSAGE_TYPE_ERROR, Path(illegal_file)))

	# Check for repeated punctuation.
	nodes = self.metadata_dom.xpath("/package/metadata/*[re:test(., '[,;]{2,}')]")
	if nodes:
		messages.append(LintMessage("t-008", "Repeated punctuation.", se.MESSAGE_TYPE_WARNING, self.metadata_file_path, LintSubmessage.from_nodes(nodes)))

	# Set some variables for later.
	transcription_source_count = 0
	page_scan_source_count = 0
	other_source_count = 0
	sources = self.metadata_dom.xpath("/package/metadata/dc:source")
	for source in sources:
		if regex.search(r"^https://[a-z\.]*(gutenberg\.org|wikisource\.org/wiki/(?!File:)|fadedpage\.com|gutenberg\.net\.au|gutenberg\.ca)", source.inner_text()):
			transcription_source_count = transcription_source_count + 1
		elif regex.search(r"^https://[a-z\.]*(hathitrust\.org|/archive\.org|books\.google\.com|google\.com/books|en\.wikisource\.org/wiki/File:|commons\.wikimedia\.org/wiki/File:)", source.inner_text()):
			page_scan_source_count = page_scan_source_count + 1
		else:
			other_source_count = other_source_count + 1

	ebook_flags["has_multiple_transcriptions"] = transcription_source_count >= 2
	ebook_flags["has_multiple_page_scans"] = page_scan_source_count >= 2
	ebook_flags["has_other_sources"] = other_source_count > 0

	messages += _lint_metadata_checks(self)
	# Check for double spacing (done here so double_spaced_files doesn't have to be passed to function).
	nodes = self.metadata_dom.xpath(f"/package/metadata//text()[re:test(., '[{se.NO_BREAK_SPACE}{se.HAIR_SPACE} ]{{2,}}')]", str)
	if nodes:
		messages.append(LintMessage("t-001", "Illegal double spacing. [hint]Hint: Sentences should be single-spaced. Spaces might include Unicode hair spaces and no-break spaces.[/hint]", se.MESSAGE_TYPE_ERROR, self.metadata_file_path, LintSubmessage.from_nodes(nodes)))

	# Check for malformed URLs.
	messages += _get_malformed_urls(self.metadata_dom, self.metadata_file_path)

	# Make sure some static files are unchanged.
	if self.is_se_ebook:
		try:
			with importlib.resources.as_file(importlib.resources.files("se.data.templates").joinpath("LICENSE.md")) as license_file_path:
				if not _file_matches_template(license_file_path, self.path / "LICENSE.md"):
					files_not_matching_templates.append(self.path / "LICENSE.md")
		except Exception:
			missing_files.append("LICENSE.md")

		try:
			with importlib.resources.as_file(importlib.resources.files("se.data.templates").joinpath("core.css")) as core_css_file_path:
				if not _file_matches_template(core_css_file_path, self.content_path / "css/core.css"):
					files_not_matching_templates.append(self.content_path / "css/core.css")

		except Exception:
			missing_files.append("css/core.css")

		try:
			with importlib.resources.as_file(importlib.resources.files("se.data.templates").joinpath("logo.svg")) as logo_svg_file_path:
				if not _file_matches_template(logo_svg_file_path, self.content_path / "images/logo.svg"):
					files_not_matching_templates.append(self.content_path / "images/logo.svg")

		except Exception:
			missing_files.append("images/logo.svg")

		try:
			with importlib.resources.as_file(importlib.resources.files("se.data.templates").joinpath("uncopyright.xhtml")) as uncopyright_file_path:
				if not _file_matches_template(uncopyright_file_path, self.content_path / "text/uncopyright.xhtml"):
					files_not_matching_templates.append(self.content_path / "text/uncopyright.xhtml")

		except Exception:
			missing_files.append("text/uncopyright.xhtml")

		try:
			with importlib.resources.as_file(importlib.resources.files("se.data.templates").joinpath("se.css")) as se_css_file_path:
				if not _file_matches_template(se_css_file_path, self.content_path / "css/se.css"):
					files_not_matching_templates.append(self.content_path / "css/se.css")

		except Exception:
			missing_files.append("css/se.css")

	# Before we start, walk the files in spine order to build a tree of sections and heading levels.
	section_tree: list[EbookSection] = _build_section_tree(self)
	# This block is useful for pretty-printing section_tree should we need to debug it in the future.
	# def dump(item, char):
	#	print(f"{char} {item.section_id} ({item.depth}) {item.has_header}")
	#	for child in item.children:
	#		dump(child, f"	{char}")
	# for section in section_tree:
	#	dump(section, "")
	# exit()

	# Load the approved properties, values, and required feature tests once per ebook.
	# The file is a CSV file with the columns Property, Requires, and Values.
	# Property is an allowed CSS property, like `color`.
	# Requires is list of comma-separated properties + values that can white list the given property in a `@supports` block, so that we don't need to define every property in `@supports`.
	# For example, `align-self` can work within a `@supports(display: flex)` block without having to *also* test for `align-self`.
	# A requirement without a value, like `column-count`, accepts any value tested by the guard.
	# Values is a comma-separated list of allowed values, for example allow `display: block` and `display: inline` but disallow `display: flex`.
	with importlib.resources.files("se.data").joinpath("allowed_css_properties.csv").open("r", encoding="utf-8") as whitelist:
		allowed_css_properties = {row["Property"]: (row["Requires"], {value.strip().lower() for value in row["Values"].split(",") if value.strip()}) for row in csv.DictReader(whitelist)}
	with importlib.resources.files("se.data").joinpath("allowed_css_pseudo_selectors.csv").open("r", encoding="utf-8") as whitelist:
		allowed_css_pseudo_selectors = {row["Selector"] for row in csv.DictReader(whitelist)}

	# Now iterate over individual files for some checks.
	# We use `os.walk()` and not `Path.glob()` so that we can ignore `.git` and its children.
	for root, directories, filenames in os.walk(self.path):
		if ".git" in directories:
			directories.remove(".git")

		for directory in natsorted(directories):
			if directory == "META-INF":
				continue

			url_safe_filename = se.formatting.make_url_safe(directory)
			if directory != url_safe_filename:
				directories_not_url_safe.append(Path(root) / directory)

		for filename in natsorted(filenames):
			file_path = se.abspath_relative_to(Path(filename), Path(root))

			if file_path.stem != "LICENSE":
				if file_path.stem == "cover.source":
					ebook_flags["has_cover_source"] = True
				else:
					url_safe_filename = se.formatting.make_url_safe(file_path.stem) + file_path.suffix
					if file_path.name != url_safe_filename:
						files_not_url_safe.append(file_path)

			if "-0" in file_path.name:
				messages.append(LintMessage("f-009", "Illegal leading [text]0[/] in filename.", se.MESSAGE_TYPE_ERROR, file_path))

			if file_path.suffix in BINARY_IMAGE_EXTENSIONS:
				messages += _lint_image_checks(self, file_path)
				continue

			if file_path.suffix in BINARY_OTHER_EXTENSIONS:
				continue

			# Read the file and start doing some serious checks!
			try:
				source_file = SourceFile(file_path, self.get_file(file_path))
			except se.InvalidEncodingException:
				# This is more to help developers find weird files that might choke `se lint`, hopefully unnecessary for end users.
				messages.append(LintMessage("f-010", "Problem decoding file as utf-8.", se.MESSAGE_TYPE_ERROR, file_path))
				continue

			if file_path.suffix == ".css" and not (self.is_se_ebook and file_path.name in ("core.css", "se.css")):
				messages += lint_css_whitelist(source_file, allowed_css_properties, allowed_css_pseudo_selectors)

			if file_path.name == "core.css":
				continue

			# Remove comments before we do any further processing.
			source_file = source_file.sub(regex.compile(r"<!--.+?-->", flags=regex.DOTALL), "")

			# Validate any intra-publication CFIs, as this isn't done by `epubcheck`.
			if file_path.suffix in (".xhtml", ".html", ".svg", ".xml", ".opf", ".ncx"):
				cfi_errors: list[LintSubmessage] = []
				for node in self.get_dom(file_path).xpath("//*[@*[local-name()='href' or local-name()='src' or local-name()='data']]"):
					for cfi in node.xpath("@*[(local-name()='href' or local-name()='src' or local-name()='data') and re:test(., '\\.opf#epubcfi\\(')]", str):
						try:
							self.resolve_epub_cfi(cfi)
						except Exception as ex:
							cfi_errors.append(LintSubmessage(escape(str(ex)), node.sourceline))
				if cfi_errors:
					messages.append(LintMessage("x-023", "Invalid CFI.", se.MESSAGE_TYPE_ERROR, file_path, cfi_errors))

				# IDs use the lowercase ASCII letters, digits, and hyphens produced by make_url_safe().
				# Manifest item IDs use filenames, which include periods.
				if not file_path.is_relative_to(self.path / "images"):
					nodes = self.get_dom(file_path).xpath("//*[@id and not(self::item and parent::manifest) and re:test(@id, '[^a-z0-9-]')]")
					if nodes:
						messages.append(LintMessage("x-024", "Illegal character in [attr]@id[/] attribute.", se.MESSAGE_TYPE_ERROR, file_path, LintSubmessage.from_node_tags(nodes)))

			# Check for potential MusicXML errors.
			if file_path.suffix == ".xml" and source_file.findall("http://www.musicxml.org/dtds/"):
				messages.append(LintMessage("f-004", "MusicXML files must end in [path].musicxml[/].", se.MESSAGE_TYPE_ERROR, file_path))

			if file_path.suffix == ".musicxml" and not self.metadata_dom.xpath("/package/metadata/meta[(@property='role') and text()='mcp']"):
				messages.append(LintMessage("m-092", "MusicXML files found, but no MARC relator [val]mcp[/] (Music copyist).", se.MESSAGE_TYPE_WARNING, file_path))

			# Ignore XML files in `./images/` because we don't care how *source* SVGs/MusicXML are internally formatted.
			if not file_path.is_relative_to(self.path / "images"):
				line_matches = source_file.findall("UTF-8")
				if line_matches:
					messages.append(LintMessage("x-001", "[text]utf-8[/] string incorrectly cased. [hint]Hint: [text]utf-8[/] must always be lowercase.[/hint]", se.MESSAGE_TYPE_ERROR, file_path, LintSubmessage.from_matches(line_matches)))

			if file_path.suffix == ".svg":
				# If this is an SVG that is in the `./images/` folder, ignore it, because it's a source that could have any kind of internal formatting.
				if file_path.is_relative_to(self.path / "images"):
					continue

				# Get the original file from the cache.
				svg_dom = self.get_dom(file_path)
				messages += _lint_svg_checks(self, source_file, svg_dom, root)
				if self.cover_path and file_path.name == self.cover_path.name:
					# For later comparison with titlepage.
					try:
						cover_svg_title = svg_dom.xpath("/svg/title/text()", str)[0].replace("The cover for ", "") # `<title>` can appear on any element in SVG, but we only want to check the root one.
					except IndexError:
						# No title.
						pass
				elif file_path.name == "titlepage.svg":
					# For later comparison with cover.
					try:
						titlepage_svg_title = svg_dom.xpath("/svg/title/text()", str)[0].replace("The titlepage for ", "") # `<title>` can appear on any element in SVG, but we only want to check the root one.
					except IndexError:
						# No title.
						pass

			if file_path.suffix == ".xml":
				xml_dom = self.get_dom(file_path)

				if xml_dom.xpath("/search-key-map") and file_path.name != "glossary-search-key-map.xml":
					messages.append(LintMessage("f-013", "Glossary search key map must be named [path]glossary-search-key-map.xml[/].", se.MESSAGE_TYPE_ERROR, file_path))

				# Make sure that everything in glossaries are in the rest of the text.
				# We’ll check the files later, and log any errors at the end.
				if file_path.name == "glossary-search-key-map.xml":
					ebook_flags["has_glossary_search_key_map"] = True
					# Map the glossary to tuples of the values and whether they’re used (initially false).
					# If a `<match>` has no `<value>` children, its `@value` must appear in the text.
					# Otherwise, each of its `<value>` children's `@value` must appear.
					for node in xml_dom.xpath("/search-key-map/search-key-group/match[@value]"):
						value_nodes = node.xpath("./value[@value]")
						if not value_nodes:
							unused_glossary_entries.append(node)
						else:
							for value_node in value_nodes:
								unused_glossary_entries.append(value_node)

			if file_path.suffix == ".xhtml":
				# Read file contents into a DOM for querying.
				dom = self.get_dom(file_path, True)

				# Inject the `m` namespace for MathML, even if there's no MathML in the file.
				# This is because we later use xpaths that *might* select MathML elements, but if the namespace isn't declared, lxml crashes instead of not selecting.
				dom.namespaces["m"] = "http://www.w3.org/1998/Math/MathML"

				# Apply stylesheets.
				# First apply the browser default stylesheet.
				stylesheets = [(self.get_file(Path("default")), "default")]
				dom.apply_css(stylesheets[0][0], stylesheets[0][1])

				# Apply any CSS files in the DOM.
				for node in dom.xpath("/html/head/link[@rel='stylesheet']"):
					css_filename = (file_path.parent / node.get_attr("href")).resolve()
					stylesheet = self.get_file(css_filename)
					stylesheets.append((stylesheet, str(css_filename)))
					dom.apply_css(stylesheet, str(css_filename))

				messages += _get_malformed_urls(dom, file_path)

				# Extract `id` attributes for later checks.
				nodes = dom.xpath("//*[@id and name() != 'section' and name() != 'article' and name() != 'figure' and name() != 'nav']")
				if nodes:
					unused_id_attrs.append((file_path, nodes))

				# Add to the short story count for later checks.
				short_story_count += len(dom.xpath("/html/body//article[contains(@epub:type, 'se:short-story')]"))

				# Check for a drama table outside an epigraph for later comparison with the ebook genre.
				if is_drama and not ebook_flags["has_drama_table"] and dom.xpath("/html/body//table[ancestor-or-self::*[contains(@epub:type, 'z3998:drama')] and not(ancestor-or-self::*[contains(@epub:type, 'epigraph')])]"):
					ebook_flags["has_drama_table"] = True

				# Check for `id` attributes that don't match the filename.
				# We simply check if there are *any* IDs that match, because we can have multiple IDs 0 for example, works that are part of a volume or subchapters with IDs.
				# Ignore `<body>`s with more than 1 `<article>`s, as those are probably short story collections.
				nodes = dom.xpath("/html/body[count(./article) < 2]//*[(name() = 'section' or name() = 'article') and @id]")

				if nodes and file_path.stem not in [node.get_attr("id") for node in nodes]:
					messages.append(LintMessage("f-015", "Filename doesn’t match [attr]@id[/] attribute of primary [xhtml]<section>[/] or [xhtml]<article>[/]. [hint]Hint: [attr]@id[/] attributes don’t include the file extension.[/hint]", se.MESSAGE_TYPE_ERROR, file_path, LintSubmessage.from_node_tags([nodes[0]])))

				# Check for unused selectors.
				if dom.xpath("/html/head/link[contains(@href, 'local.css')]"):
					for selector in local_css_selectors:
						try:
							if dom.css_select(selector):
								unused_selectors.remove(selector)
						except se.NotImplementedException:
							# This gets thrown on some selectors not yet implemented by lxml, like `*:first-of-type`.
							unused_selectors.remove(selector)
							continue
						except Exception as ex:
							raise se.InvalidCssException(f"Couldn’t parse CSS in or near this line: [css-selector]{selector}[/]: {ex}")

				# Update our list of `local.css` selectors to check in the next file.
				local_css_selectors = list(unused_selectors)

				# Done checking for unused selectors.
				if not ebook_flags["has_mathml"] and dom.xpath("/html/body//m:math"):
					ebook_flags["has_mathml"] = True

				# Check if this is a frontmatter file, but exclude the titlepage, imprint, and toc.
				if not ebook_flags["has_frontmatter"] and dom.xpath("/html//*[contains(@epub:type, 'frontmatter') and not(descendant-or-self::*[re:test(@epub:type, '\\b(titlepage|imprint|toc)\\b')])]"):
					ebook_flags["has_frontmatter"] = True

				# Do we have a half title?
				# Sometimes the half title might not be a section, like in _Cane_ by Jean Toomer.
				if not ebook_flags["has_halftitle"] and dom.xpath("/html/body//*[contains(@epub:type, 'halftitlepage')]"):
					ebook_flags["has_halftitle"] = True

				# Add new CSS classes to global list.
				if file_path.name not in IGNORED_FILENAMES:
					for node in dom.xpath("//*[@class]"):
						for css_class in node.get_attr("class").split():
							xhtml_css_classes[css_class].append((file_path, node))

				for node in dom.xpath("//*[@id]"):
					node_id = node.get_attr("id", True)
					id_nodes[node_id].append((file_path, node))

				# Get the title of this file to compare against the ToC later.
				# We ignore the ToC file itself.
				# Also ignore files that have more than 3 top-level `<section>`s or `<article>`s, as these are probably compilation works that will have unique titles.
				if not dom.xpath("/html/body/nav[contains(@epub:type, 'toc')]") and not dom.xpath("/html/body[count(./section) + count(./article) > 3]"):
					try:
						header_text = dom.xpath("/html/head/title/text()", str)[0]
					except Exception:
						header_text = ""

					if header_text != "":
						headings.append((header_text, str(file_path)))

				# Check for double spacing.
				# Exclude any table cells which contain quotation marks followed by multiple spaces, as those are probably ditto marks.
				nodes = dom.xpath(f"//text()[re:test(., '[{se.NO_BREAK_SPACE}{se.HAIR_SPACE} ]{{2,}}') and not(ancestor::td[re:test(., '”[{se.NO_BREAK_SPACE}{se.HAIR_SPACE} ]+”')])]", str)
				if nodes:
					if len(nodes) <= 10:
						# Only include actual matching nodes if there's less than a certain number, because if we're linting a raw transcription, every single element might have double spaces!
						messages.append(LintMessage("t-001", "Illegal double spacing. [hint]Hint: Sentences should be single-spaced. Spaces might include Unicode hair spaces and no-break spaces.[/hint]", se.MESSAGE_TYPE_ERROR, file_path, LintSubmessage.from_nodes(nodes)))
					else:
						# Only list the filename.
						messages.append(LintMessage("t-001", "Illegal double spacing. [hint]Hint: Sentences should be single-spaced. Spaces might include Unicode hair spaces and no-break spaces.[/hint]", se.MESSAGE_TYPE_ERROR, file_path))

				# Collect certain `<abbr>` elements to check that required styles are included, but not in the colophon.
				if not dom.xpath("/html/body/*[contains(@epub:type, 'colophon')]"):
					# For now, temperature, acronym, and era are the only `<abbr>`s with required styles.
					abbr_elements_requiring_css += dom.xpath(f"/html/body//abbr[re:test(@epub:type, '\\b({"|".join(ABBR_REQUIRING_STYLES)})\\b')]")

				# Check and log missing glossary keys.
				if ebook_flags["has_glossary_search_key_map"] and file_path.name not in IGNORED_FILENAMES:
					# Remove all noterefs, as their anchor text will otherwise immediately follow a potential glossary term, defeating the below regex.
					dom_copy = deepcopy(dom)
					for node in dom_copy.xpath(".//a[contains(@epub:type, 'noteref')]"):
						node.remove()

					source_text = dom_copy.xpath("/html/body")[0].inner_text()
					if dom.xpath("/html/body//section[contains(@epub:type, 'glossary')]"):
						nodes = dom_copy.xpath("/html/body//dd[contains(@epub:type, 'glossdef')]")
						source_text = " ".join([node.inner_text() for node in nodes])

					# Remove unused glossary entries from our list if they appear in this file.
					# This style of list comprehension seems to do an in-place replacement instead of copying the array; see <https://stackoverflow.com/a/1207461>.
					unused_glossary_entries[:] = (node for node in unused_glossary_entries if not regex.search(r"(?<!\w)\L<val>(?!\w)", source_text, flags=regex.IGNORECASE, val=[node.get_attr("value")]))

				# Test against word boundaries to not match `halftitlepage`.
				if dom.xpath("/html/body/section[re:test(@epub:type, '\\btitlepage\\b')]"):
					special_file = "titlepage"
				elif dom.xpath("/html/body/section[contains(@epub:type, 'colophon')]"):
					special_file = "colophon"
				elif dom.xpath("/html/body/section[contains(@epub:type, 'imprint')]"):
					special_file = "imprint"
				elif dom.xpath("/html/body/section[contains(@epub:type, 'endnotes')]"):
					special_file = "endnotes"
				elif dom.xpath("/html/body/nav[contains(@epub:type, 'loi')]"):
					special_file = "loi"
				else:
					special_file = None

				if special_file in SPECIAL_FILES:
					messages += _lint_special_file_checks(self, source_file, dom, ebook_flags, special_file)

				if file_path.name not in IGNORED_FILENAMES:
					# Does this book look like a collection? It does if there is a `bodymatter` section that only contains `<article>` children, and none of the titles are roman numerals.
					nodes = dom.xpath("/html/body[contains(@epub:type, 'bodymatter') and ./article and count(./*[name() != 'article']) = 0 and not(./article/*[re:test(name(), '^h[1-6]$') and contains(@epub:type, 'z3998:ordinal')]) and not(./article/hgroup//*[contains(@epub:type, 'z3998:ordinal')]) and not(./article/header/hgroup//*[contains(@epub:type, 'z3998:ordinal')])]")
					if nodes:
						does_ebook_look_like_collection = True

				missing_styles += _update_missing_styles(file_path, dom, local_css)

				messages += _lint_xhtml_css_checks(source_file, dom)

				messages += _lint_xhtml_metadata_checks(self, source_file.filename, dom)

				messages += _lint_xhtml_syntax_checks(self, source_file, dom, ebook_flags, language, section_tree)

				(typography_messages, missing_files) = _lint_xhtml_typography_checks(self, source_file, dom, special_file, ebook_flags, missing_files)
				messages += typography_messages

				messages += _lint_xhtml_xhtml_checks(source_file, dom)

				messages += _lint_xhtml_typo_checks(source_file, dom, special_file)

	if self.cover_path and cover_svg_title != titlepage_svg_title:
		messages.append(LintMessage("s-028", "[xhtml]<title>[/] elements in cover SVG and titlepage SVG don’t match.", se.MESSAGE_TYPE_ERROR, self.cover_path))

	if ebook_flags["has_frontmatter"] and not ebook_flags["has_halftitle"]:
		messages.append(LintMessage("s-020", "Frontmatter found, but no half title page.", se.MESSAGE_TYPE_ERROR, self.metadata_file_path))

	if self.is_se_ebook and not ebook_flags["has_cover_source"]:
		missing_files.append("images/cover.source.jpg")

	if ebook_flags["has_mathml"]:
		# Check for MathML, and no `MathML` / `describedMath` `accessibilityFeature`.
		if not self.metadata_dom.xpath("/package/metadata/meta[@property='schema:accessibilityFeature' and text() = 'describedMath']"):
			messages.append(LintMessage("m-077", "MathML found in ebook, but no [val]schema:accessibilityFeature[/] properties set to [val]MathML[/] and [val]describedMath[/] in metadata.", se.MESSAGE_TYPE_ERROR, self.metadata_file_path))

	# Check for classes used but not in CSS, and classes only used once.
	for css_class, nodes_tuples in xhtml_css_classes.items():
		# `nodes_tuples` is a list of tuples of `(Path, list[EasyXmlElement])`.
		if css_class not in IGNORED_CLASSES and f".{css_class}" not in self.local_css:
			nodes_tuple = nodes_tuples[0]
			messages.append(LintMessage("x-013", "CSS class found in XHTML, but not any CSS file.", se.MESSAGE_TYPE_ERROR, nodes_tuple[0], LintSubmessage.from_node_tags([nodes_tuple[1]])))

		if len(nodes_tuples) == 1 and css_class not in IGNORED_CLASSES and not regex.match(r"^i[0-9]+$", css_class):
			# Don't count ignored classes *or* `i[0-9]` which are used for poetry styling.
			nodes_tuple = nodes_tuples[0]
			messages.append(LintMessage("c-008", "CSS class only used once. [hint]Hint: Craft a selector instead of a single-use class.[/hint]", se.MESSAGE_TYPE_WARNING, nodes_tuple[0], LintSubmessage.from_node_tags([nodes_tuple[1]])))

	# We have a list of `id` attributes in the ebook. Now iterate over all XHTML files again to ensure each one has been used.
	if unused_id_attrs:
		sorted_filenames: list[Path] = []

		# `href` links are mostly found in endnotes, so if there's an endnotes file process it first to try to speed things up a little.
		for file_path in self.content_path.glob("**/*"):
			if file_path.suffix in (".xhtml", ".xml"):
				dom = self.get_dom(file_path)
				if dom.xpath("/html/body/section[contains(@epub:type, 'glossary') or contains(@epub:type, 'endnotes')]") or dom.xpath("/search-key-map"):
					sorted_filenames.insert(0, file_path)
				else:
					sorted_filenames.append(file_path)

		for file_path in sorted_filenames:
			xhtml = self.get_file(file_path)

			for i, (file_path, nodes_list) in enumerate(unused_id_attrs):
				indices_to_delete: list[int] = []

				# Walk each node with an `id`. If we find the `id` in this file, mark the node to be deleted.
				for j, node in enumerate(nodes_list):
					attr = node.get_attr("id")

					# We use a simple `in` check instead of xpath or regex because it's an order of magnitude faster on really big ebooks with lots of IDs, like _Pepys_.
					if f"#{attr}\"" in xhtml or f"aria-labelledby=\"{attr}\"" in xhtml:
						indices_to_delete.append(j)

				if indices_to_delete:
					# Rebuild the tuple for this file to use in the next iteration.
					unused_id_attrs[i] = (file_path, [val for i, val in enumerate(nodes_list) if i not in indices_to_delete])

		for _, (file_path, nodes_list) in enumerate(unused_id_attrs):
			if nodes_list:
				messages.append(LintMessage("x-018", "Unused [attr]@id[/] attribute.", se.MESSAGE_TYPE_ERROR, file_path, LintSubmessage.from_node_tags(nodes_list)))

	if files_not_url_safe:
		files_not_url_safe_strings: list[str] = []
		try:
			files_not_url_safe_strings = self.repo.git.files_not_url_safe_strings([str(f.relative_to(self.path)) for f in files_not_url_safe]).split("\n")
			if files_not_url_safe_strings and str(files_not_url_safe[0]) == "":
				files_not_url_safe_strings = []
		except Exception:
			# If we can't initialize Git, then just pass through the list of illegal files.
			pass

		for filepath_string in files_not_url_safe_strings:
			filepath = Path(filepath_string)
			url_safe_filename = se.formatting.make_url_safe(filepath.stem) + filepath.suffix
			messages.append(LintMessage("f-008", "Filename isn’t URL-safe.", se.MESSAGE_TYPE_ERROR, filepath, [LintSubmessage(f"Found: {filepath.name}\nExpected: {url_safe_filename}")]))

	if directories_not_url_safe:
		directories_not_url_safe_strings: list[str] = []
		try:
			directories_not_url_safe_strings = self.repo.git.ls_files([str(f.relative_to(self.path)) for f in directories_not_url_safe]).split("\n")

			if directories_not_url_safe_strings and directories_not_url_safe_strings[0] == "":
				directories_not_url_safe_strings = []

			# Git doesn't store directories, only files. So the above output will be a list of files within a badly-named directory.
			# To get the directory name, get the parent of the file that Git outputs.
			for index, filepath_string in enumerate(directories_not_url_safe_strings):
				filepath = Path(filepath_string)
				directories_not_url_safe_strings[index] = filepath.parent.name

			# Remove duplicates.
			directories_not_url_safe_strings = list(set(directories_not_url_safe_strings))
		except Exception:
			# If we can't initialize Git, then just pass through the list of illegal files.
			pass

		for filepath_string in directories_not_url_safe_strings:
			filepath = Path(filepath_string)
			url_safe_filename = se.formatting.make_url_safe(filepath.stem)
			messages.append(LintMessage("f-008", f"Filename isn’t URL-safe. Expected: [path]{url_safe_filename}[/].", se.MESSAGE_TYPE_ERROR, filepath))

	if id_nodes:
		# Narrow down `id`s to a list of ones that appear more than once.
		duplicate_ids: dict[str, list[tuple[Path, EasyXmlElement]]] = defaultdict(list)

		for _, nodes_tuple_list in id_nodes.items():
			if len(nodes_tuple_list) > 1:
				for nodes_tuple in nodes_tuple_list:
					path_string = str(nodes_tuple[0])
					duplicate_ids[path_string].append(nodes_tuple)

		for _, nodes_tuples in duplicate_ids.items():
			# `nodes_tuples` is a list of tuples of `(Path, list[EasyXmlElement])`.
			nodes = [node for (_, node) in nodes_tuples]
			file_path = nodes_tuples[0][0]
			messages.append(LintMessage("x-017", "[attr]@id[/] attribute value used more than once in ebook.", se.MESSAGE_TYPE_ERROR, file_path, LintSubmessage.from_node_tags(nodes)))

	# Check our headings against the ToC and landmarks.
	headings = list(set(headings))
	toc_dom = self.get_dom(self.toc_path)
	toc_headings: list[tuple[str, str]] = []
	toc_entries = toc_dom.xpath("/html/body/nav[@epub:type='toc']//a")

	# Match ToC headings against text headings.
	for node in toc_entries:
		# Remove `#` anchors after filenames (for books like Aesop's _Fables_).
		# Resolve the path to ensure that symlinks are compared consistently, as `headings` will contain only resolved paths.
		entry_file = (self.content_path / regex.sub(r"#.+$", "", node.get_attr("href"))).resolve()
		toc_headings.append((node.inner_text(), str(entry_file)))

	missing_headings: dict[str, list[str]] = defaultdict(list)

	for heading in headings:
		# Some compilations, like _Songs of a Sourdough_, have their title in the half title, so check against that before adding an error.
		# Ignore the half title page, because its text may differ in collections with only one file, like _Father Goriot_ or _The Path to Rome_.
		if heading not in toc_headings and Path(heading[1]).name != 'halftitlepage.xhtml' and (heading[0], str(self.path / "src/epub/text/halftitlepage.xhtml")) not in toc_headings:
			file_string = heading[1]
			missing_headings[file_string].append(heading[0])

	for file_string, headings_list in missing_headings.items():
		messages.append(LintMessage("m-045", "Heading not found in the ToC.", se.MESSAGE_TYPE_ERROR, Path(file_string), headings_list))

	for element in abbr_elements_requiring_css:
		# All `<abbr>` elements have an `epub:type` because we selected them based on `epub:type` in the xpath.
		attr = element.get_attr("epub:type")
		if attr:
			for value in attr.split():
				if value in ABBR_REQUIRING_STYLES and f"[epub|type~=\"{value}\"]" not in self.local_css:
					missing_styles.append(element)

	messages += _lint_image_metadata_checks(self, ebook_flags["has_images"])

	if missing_styles:
		messages.append(LintMessage("c-006", "Semantic found, but missing corresponding CSS style.", se.MESSAGE_TYPE_ERROR, local_css_path, LintSubmessage.from_node_tags(missing_styles)))

	if missing_files:
		messages.append(LintMessage("f-002", "Missing expected file or directory.", se.MESSAGE_TYPE_ERROR, self.metadata_file_path, missing_files))

	if unused_selectors:
		matches: list[tuple[str, int]] = []
		for selector in unused_selectors:
			matches += css_source_file.find_selector(selector)

		messages.append(LintMessage("c-002", "Unused CSS selectors.", se.MESSAGE_TYPE_ERROR, local_css_path, LintSubmessage.from_matches(matches, formatting_tag="css-selector")))

	if short_story_count and not self.metadata_dom.xpath("//meta[@property='schema:genre' and text() = 'Shorts']"):
		messages.append(LintMessage("m-027", "[val]se:short-story[/] semantic inflection found, but no [val]schema:genre[/] with the value of [val]Shorts[/].", se.MESSAGE_TYPE_ERROR, self.metadata_file_path))

	if is_drama and not ebook_flags["has_drama_table"]:
		messages.append(LintMessage("m-095", "[val]schema:genre[/] is [val]Drama[/], but no [val]z3998:drama[/] element.", se.MESSAGE_TYPE_ERROR, self.metadata_file_path))

	if unused_glossary_entries:
		messages.append(LintMessage("m-070", "Glossary entry not found in the text.", se.MESSAGE_TYPE_ERROR, self.content_path / "glossary-search-key-map.xml", LintSubmessage.from_nodes(unused_glossary_entries)))

	# Does this book look like a collection? It does if there is a `bodymatter` section that only contains `<article>` children.
	if does_ebook_look_like_collection:
		nodes = self.metadata_dom.xpath("/package/metadata/meta[@property='schema:additionalType' and text()='http://schema.org/Collection']")
		if not nodes:
			messages.append(LintMessage("m-079", "Ebook looks like a collection, but no [xml]<meta property=\"schema:additionalType\">http://schema.org/Collection</meta>[/] element in metadata.", se.MESSAGE_TYPE_WARNING, self.metadata_file_path))

	for file_not_matching_template in files_not_matching_templates:
		messages.append(LintMessage("f-003", "File doesn’t match template.", se.MESSAGE_TYPE_ERROR, file_not_matching_template))

	if not allowed_messages:
		allowed_messages = []

	messages = _lint_process_ignore_file(self, lint_ignore_dom, allowed_messages, messages)

	messages = natsorted(messages, key=lambda x: ((str(x.filename.name) if x.filename else "") + " " + x.code), alg=ns.PATH)

	return messages
