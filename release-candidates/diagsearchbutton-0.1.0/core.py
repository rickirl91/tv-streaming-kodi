"""Exact upstream AF3 3.5.11 Home button patch, diag route only."""
import hashlib
from xml.etree import ElementTree as ET

SKIN_ID = 'skin.arctic.fuse.3'
SKIN_VERSION = '3.5.11'
ADDON_ID = 'script.tvstreaming.diagsearchbutton'
SEARCH_ID = 'script.tvstreaming.diagsearch'
UPSTREAM_BLOB = '1d2bf42c1817cd91b2e74e3ae34ff496b39015a5'
TARGET = "    <include name=\"Home_ControlList_Item_MultiSearch\">\n        <include content=\"Home_ControlList_Item\">\n            <param name=\"label\">$LOCALIZE[137]</param>\n            <param name=\"icon\">special://skin/extras/icons/search.png</param>\n            <param name=\"action\">RunScript(script.skinvariables,run_multisearch,tmdbhelper_container,progress_dialog$VAR[Value_MultiSearch_Layout_Param]$VAR[Value_MultiSearch_Discover_Param])</param>\n            <param name=\"enabled\">[!Skin.HasSetting(HomeSwitcher.DisableSearch)]</param>\n            <param name=\"visible\">$EXP[Exp_Hubs_Window_IsMultiSearch]</param>\n            <param name=\"mod\">$PARAM[mod]</param>\n        </include>\n    </include>"
ORIGINAL = 'RunScript(script.skinvariables,run_multisearch,tmdbhelper_container,progress_dialog$VAR[Value_MultiSearch_Layout_Param]$VAR[Value_MultiSearch_Discover_Param])'
REPLACEMENT = 'RunScript(script.tvstreaming.diagsearch)'
COND = 'String.IsEqual(System.ProfileName,diag)'
MARKER = 'TVStreaming-DiagSearchButton-v1'
ENABLED = '[!Skin.HasSetting(HomeSwitcher.DisableSearch)]'
INCLUDE = 'Home_ControlList_Item_MultiSearch'

def blob_sha(data):
    return hashlib.sha1(b'blob ' + str(len(data)).encode('ascii') + b'\0' + data).hexdigest()

def rewrite(raw):
    """Narrow byte-preserving transform; called after full-file guard."""
    if MARKER.encode() in raw:
        raise ValueError('Existing diagnostic patch detected.')
    nl = '\r\n' if b'\r\n' in raw else '\n'
    old = TARGET.replace('\n', nl).encode()
    if raw.count(old) != 1:
        raise ValueError('Exact Search include not unique.')
    start = TARGET.index('        <include content=')
    end = TARGET.rindex('    </include>')
    branch = TARGET[start:end]
    native = branch.replace(ENABLED, ENABLED + ' + ![' + COND + ']')
    diag = branch.replace(ORIGINAL, REPLACEMENT).replace(ENABLED, ENABLED + ' + [' + COND + ']')
    changed = (TARGET[:start] + '        <!-- ' + MARKER + ' -->\n' + diag + native + TARGET[end:]).replace('\n', nl).encode()
    result = raw.replace(old, changed, 1)
    tree = ET.fromstring(result)
    nodes = tree.findall('./include[@name="' + INCLUDE + '"]')
    if len(nodes) != 1:
        raise ValueError('Unexpected Search include count.')
    items = nodes[0].findall('include')
    if len(items) != 2:
        raise ValueError('Expected two exclusive routes.')
    params = [{p.get('name'): p.text for p in item.findall('param')} for item in items]
    if params[0]['action'] != REPLACEMENT or params[1]['action'] != ORIGINAL:
        raise ValueError('Action verification failed.')
    if params[0]['enabled'] != ENABLED + ' + [' + COND + ']' or params[1]['enabled'] != ENABLED + ' + ![' + COND + ']':
        raise ValueError('Profile guard verification failed.')
    for key in ('label','icon','visible','mod'):
        if params[0][key] != params[1][key]:
            raise ValueError('Appearance or navigation changed.')
    return result

def patch(raw):
    if blob_sha(raw.replace(b'\r\n', b'\n')) != UPSTREAM_BLOB and blob_sha(raw) != UPSTREAM_BLOB:
        raise ValueError('Installed Includes_Home.xml differs from upstream v3.5.11; no changes made.')
    return rewrite(raw)
