"""Windows hidden-paste regression: never persist Ctrl+V as a credential."""
import pytest
from trendflow.gateway.secret_input import read_windows
from trendflow.gateway.security import Vault


def read(sequence, clipboard='test-key-only'):
    chars = iter(sequence); output = []; pasted = []
    def paste(): pasted.append(True); return clipboard
    value = read_windows(lambda: next(chars), paste, output.append)
    return value, output, pasted


def test_ctrl_v_pastes_without_echo():
    value, output, pasted = read('\x16\r')
    assert value == 'test-key-only'
    assert output == ['\n'] and pasted == [True]
    assert '\x16' not in value


def test_typing_backspace_and_extended_keys():
    value, output, pasted = read('ab\bcd\xe0K\r')
    assert value == 'acd' and output == ['\n'] and not pasted


@pytest.mark.parametrize('value', ['', '   ', '\x16', 'key\x16', 'key\tvalue', 'key\nvalue', 'key\rvalue', 'key\x00', 'key\x7f', 'key value'])
def test_vault_rejects_invalid_keys(value):
    assert not Vault.valid_key(value)


def test_valid_key_trimmed_and_never_printed():
    assert Vault.valid_key('  ordinary-test-key  ')
    value, output, pasted = read('\x16\r', 'ordinary-test-key')
    assert value == 'ordinary-test-key' and value not in ''.join(output)


@pytest.mark.parametrize('value', ['test\nsecond-line', 'test\r', '\x16'])
def test_bad_clipboard_is_rejected(value):
    with pytest.raises(ValueError): read('\x16\r', value)


def test_ctrl_c_cancels():
    with pytest.raises(KeyboardInterrupt): read('\x03')


def test_other_controls_not_saved():
    with pytest.raises(ValueError): read('\x01\r')


def test_existing_invalid_vault_entry_is_not_forwarded(monkeypatch):
    import sys
    from types import SimpleNamespace
    import trendflow.gateway.security as security
    monkeypatch.setattr(security.os, 'name', 'nt')
    monkeypatch.setitem(sys.modules, 'win32cred', SimpleNamespace(CRED_TYPE_GENERIC=1,
        CredRead=lambda *args: {'CredentialBlob': '\x16'.encode('utf-16-le')}))
    with pytest.raises(security.GatewayError, match='invalid_stored_credential_reenter'):
        Vault().get('unit-test-only')
