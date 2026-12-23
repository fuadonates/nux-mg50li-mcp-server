"""Golden tests for the existing MG-50Li USB captures, entirely offline.

Literal frames, unpacked payloads, headers and hashes come from
notas/minado-capturas-usb-2026-12-14.md (captures 01 and 04). The tests that read the
real .pcap files are skipped when the external respaldo/mapeo folder is not present.
No MIDI port is opened and nothing is sent to the pedal.
"""

from __future__ import annotations

import hashlib
import math
import struct
from pathlib import Path

import pytest

from nux_mg50_mcp.midi import user_amp, user_ir
from nux_mg50_mcp.midi.capture import extract_midi
from nux_mg50_mcp.midi.mg50_protocol import HEADER, pack7, parse_message, unpack7

CAPTURES = Path(__file__).resolve().parents[2] / "respaldo" / "mapeo"
CAPTURE_01 = CAPTURES / "usb_capture_01.pcap"
CAPTURE_04 = CAPTURES / "usb_capture_04_ir.pcap"

IR_IMPULSE_SHA256 = "325e9478d8266400af6872b1184819da145b1b1effbf9e1aaef3a110c66c2bd9"
IR_IDS = [n for n in range(60) for n in (n, n + 60)]


def _h(text: str) -> bytes:
    return bytes.fromhex(text)


# Frames and unpacked payloads captured from the pedal (captures 01 and 04).
CMD04_REPLY_01 = _h("f000217a7004021223003400000000f7")
CMD04_REQUESTS_01 = _h("f000217a700400f7")
PAYLOAD_04_01 = _h("92118006000000")
CMD15_REPLY_01 = _h("f000217a701502030a020000000000f7")
CMD15_REQUESTS_01 = _h("f000217a701500f7")
PAYLOAD_15_01 = _h("03850000000000")
CMD14_REPLY_01 = _h(
    "f000217a70140266003060400103060c00481123460c19326410130300000c0048012006400c003200480110"
    "000000010028100020000000000008100000000002000000000000327c0200f7"
)
CMD14_REQUESTS_01 = _h("f000217a701400f7")
PAYLOAD_14_01 = _h(
    "66000c0c0c0c0c0c00323232323232326432000018006400640032003200320001000001000a020001000000"
    "00010100000001000000000032be00"
)
CMD04_REPLY_04 = _h("f000217a7004021223003400000000f7")
CMD04_REQUESTS_04 = _h("f000217a700400f7")
PAYLOAD_04_04 = _h("92118006000000")
CMD15_REPLY_04 = _h("f000217a7015020225020000000000f7")
CMD15_REQUESTS_04 = _h("f000217a701500f7")
PAYLOAD_15_04 = _h("82920000000000")
CMD14_REPLY_04 = _h(
    "f000217a70140266003060400103060c00481123460c19326410130300000e0048012006400c003200480110"
    "200000010028100020000000000008100000000002000000000000327c0200f7"
)
CMD14_REQUESTS_04 = _h("f000217a701400f7")
PAYLOAD_14_04 = _h(
    "66000c0c0c0c0c0c0032323232323232643200001c006400640032003200320001010001000a020001000000"
    "00010100000001000000000032be00"
)
IR_REQ_0 = _h("f000217a7057000000100000000000000000000000f7")
IR_REQ_60 = _h("f000217a7057003c00100000000000000000000000f7")
IR_REQ_1 = _h("f000217a7057000100100000000000000000000000f7")
IR_REQ_61 = _h("f000217a7057003d00100000000000000000000000f7")
IR_REQ_59 = _h("f000217a7057003b00100000000000000000000000f7")
IR_REQ_119 = _h("f000217a7057007700100000000000000000000000f7")
IR_REP_0 = _h(
    "f000217a7057020000100000000000004800000020000000003c2a744b103969680562662d5a316f64441103"
    "000000000000000000000000000000000000f7"
)
IR_REP_60 = _h(
    "f000217a7057023c0010000000000000480000000000000000346952254b162d5a3401000000000000000000"
    "000000000000000000000000000000000000f7"
)
IR_REP_1 = _h(
    "f000217a705702010010000000000000480000000000000000346952254b162d5a3401000000000000000000"
    "000000000000000000000000000000000000f7"
)
IR_REP_119 = _h(
    "f000217a705702770010000000000000480000000000000000346952254b162d5a3401000000000000000000"
    "000000000000000000000000000000000000f7"
)
IR_BODY_LOADED = _h("010000004f455f42726974416c6e69636f32313200000000000000000000000000000000")
IR_BODY_EMPTY = _h("000000002d2d2d2d2d2d2d2d000000000000000000000000000000000000000000000000")
IR_WRITE_FIRST = _h(
    "f000217a70570101000400000000000000000100002b4c5c73643d1f3e0e240d066869097b021d6b0b425013"
    "3439093a02200f2127716f11746c160c424e7a172868593444041d496f4450131c16053a76071a206723066c"
    "7374437d394e2c570767117e21701c420f1a4e13676164390e05361d47485d6c736c73723f4e53181468090d"
    "26031d12323150631e36033a782a092007201101744c6b5e400e57481168517869011d0e3b7a4f4378647239"
    "00f7"
)
IR_WRITE_LAST = _h(
    "f000217a70570101000400006b07000000000100603c31067b6c4246314f166b7a7569036e501e661c146803"
    "2002423c4a07022d173e0a14785a172b792e1357626b4d4958671d193c50631333534f3c30797d4407115832"
    "773e47021a6f472248747d01644d5e486d79684b2b43603c1b027637171a683579106a79280f14267b757915"
    "57561e007e1b654301770e3d1f26475d3774212a7c2a6165492f084e25790d145e0e5f657e4b707b270a6b3d"
    "01f7"
)
IR_WRITE_TAIL = _h(
    "f000217a70570101000400007c07000000000100003f1d157b4a6136282f75246273751f2a225e234a3f601b"
    "0d6f453b312b7b2d574220617302f7"
)
IR_WRITE_NAME = _h(
    "f000217a70570101000c0000000000004800000020000000003c2a744b103969680562662d5a316f64441103"
    "000000000000000000000000000000000000f7"
)
IR_NAME_RECORD = _h("010000004f455f42726974416c6e69636f32313200000000000000000000000000000000")
IR_ACK_FIRST = _h("f000217a7057030100040000000000000000010000f7")
IR_ACK_LAST_IMPULSE = _h("f000217a70570301000400007c0700000000010000f7")
IR_ACK_NAME = _h("f000217a70570301000c0000000000004800000000f7")
IR_IMPULSE = _h(
    "ac98dc39b9f7f139480d033a9dd80b3aeb85103aa1e5123a01e8113ac5df113adbc2103af517143a4b23123a"
    "c937113ae1580a3afb41033a8f0cec397dd8cf3959d7c339e20fc139c287c6393987c93947c1d63922bbec39"
    "7b2eff39a7180a3ad1300d3a12590c3af6d8063abc2a013a8022013a73ed053aaec8083a8a4f073a8e9dfe39"
    "c493e5393d00db397c46d539db80d4390f2bdb39418edf395b2ce039a976e239e715ef390158fa395851003a"
    "8ee6fb3973c9f83919e5fd39a500003aff34053af1b8073afaaf083a8b96093ab4020d3a9f6f183ad742263a"
    "35862d3a5d86263a4b101a3a3ca0073ac525e0390bedac395f6d89398ea25c3940292e3994f40239bfe4ce38"
    "92ecc138828cc438b8a0da387e760139a1d4fd38a9f301393686e138c0820039d24a1239b7dd3839186d5439"
    "25285f398364593900de5539c7a745390d424939eeda6039c5d884392b889f3937bfc939401df739f80a163a"
    "6d49263a6ec8283a1ecd143a5e81fc39eb06c239fe0e9539a24a4439b88be7383264e737570803b844868bb8"
    "bf6f88b86e8489b80d398db8885cedb806741bb9369959b905c371b94e7d8cb9647a90b9b92999b9ee88a7b9"
    "4d07c6b91e78e0b9638f03baf3b411bab5be21bab9662bba241533badcce2fba984529bae77f16ba35ba03ba"
    "f4c2dfb94c88c3b927f5bcb92684d4b98470f8b9e0fc14ba685f2cba69803ebaf46b48ba8d814aba0e0a49ba"
    "69874bbab04e4cba1e5553ba739f5ebaabfa76ba8e3489ba57d297ba5248a3ba5cf4abba9ea7b2baa9b8b8ba"
    "e86abdba0323c3ba95edc3ba69a8c3ba4b7cbebab469b9ba7d94b0ba90b1aabaabfda5baf099a4bad433a4ba"
    "658da2ba96929cba702996ba06d28bbab6c184bad1ba7aba206172ba0b756bba7e656cba634869baa27b6bba"
    "96be65ba2bc760ba947056bad05c56ba7a9a55babd3f5cba276f61baf8eb66badfb068ba13d364ba7c335dba"
    "c9c65cbaef9b53baf2bf48ba743832ba27fa1abac14a00ba9c04d5b9e6d8a8b9f9ee95b93c578ab92f088ab9"
    "017c87b9845e80b9e31b60b9c09e34b9908beeb87ac091b8e84716b7e163f537cde3783893af6338e4d54538"
    "b0fc923788bfbbb7c63db6b824b513b971303db92d6c53b964a45eb935ae4cb960e72db988220ab98a58f7b8"
    "3c6a02b9d82d33b9fb1669b9124694b9f2f39eb9ce94a2b9d10195b9547883b9cf1c61b91d8d53b9d5ce5ab9"
    "608081b9934d95b9e039a7b9e6d8a8b9998ea6b9d6a291b978e977b9520438b9f5be01b9b61a97b8233fcdb7"
    "50d706388c7e673861209638bcfdb73808deaa38b7189c38b5ccbb3806f518397eb06439021c9c3992a1c939"
    "b290f03913eb063abb04113a331c1e3a591b2f3a05a73d3ab8fe4a3ae03b563a8c915f3a8596683a5c7c6a3a"
    "11796a3af0a96d3a0d28783a3b2f853a38a88d3a872b923a2645933ae5028f3a5d8b843a79e06f3a6600543a"
    "f744453a370a423a181b4f3a59d2653a8e55813a81568b3a74f4923aa8bf913a27668b3a9605803ac73d6a3a"
    "c7ca523a66a7413a5d5e3b3aeb6b3f3af533483a310d503a600f4d3a7ffe3f3a1dc1293aba20113a0830e439"
    "d59db33985369539562b903975c39f399024c2398fa0e139e74bf4396d52e2398d15c03954ae883989294b39"
    "33811b39f1a54339a0b18839c44fc6392061f23956110b3a7ecf133a20af193a56e2123a1f8e073a9d83d739"
    "304f8c394993923855a7afb8e5ad5ab980bd83b943d183b9204343b910480fb90346eab8c50e0ab9157d01b9"
    "bd4b13b95b9fc3b8bfe4ceb74956b43802fb09393faa2b39564e1d39771d1a39bebede38fe6c053982203a39"
    "50d78639fd469539ed3190396ea03d3984ed1738b3b202b9772656b985f458b9af23feb82465bdb6be362039"
    "79c28c390177a93985b59739d53a65398ea2dc3831a1c5357417d4b891bd15b925504ab915714ab9bf7844b9"
    "55bc22b9b3bb3eb9633a4fb90e7175b9838388b9b839aeb9ac41c5b91cfbd8b91087d0b9023acbb9fdb29fb9"
    "b88b67b9069c06b9e523a1b8ab147cb899f5d2b8bf471db97ac94db9b12b3fb964882ab9e2141fb9535b4fb9"
    "232399b98686d3b9759905ba5b0212baa7970cbacf07eeb92233aeb9d6386ab9937500b9aeeb95b82080a1b8"
    "12590cb91da04bb94f6a7cb998378fb9f502a1b942a6b5b99ce1c7b90956d4b9d939d2b916cdbfb9aed6a2b9"
    "052f7cb9aff256b919ff4eb92a3566b935f088b921129cb917d29db9f7718eb9bc2e5fb972ea22b9bdc0d9b8"
    "6f828eb8947385b87a72b6b85137dab88a200fb940d01bb9b43a41b905eb5cb9941973b947aa80b9a0fa85b9"
    "a0308bb993839ab9129dabb9719cc7b9aef4d1b95ff0e9b94377f1b909da00bacbf608baa24815ba5db51eba"
    "ee8827ba5f3226ba170823ba80301bba74a91aba4cbc19baef2d1aba2dc814baa2930dba288508bacb5b06ba"
    "cf2afbb90444efb9b380dbb91895bfb9ab919bb9e3af55b93fb3e7b81d8417b7706d9b38414f1e3942ea5439"
    "f1ae7f39874792393f61ae3969ecc8397d67e739be17f1392792ee39ed5bde399dccd4395074b839b1309d39"
    "f2407a39d8715239cc8325399ab8f438f5839e38ffd69438e08d5b38bfd15638683e9a389e00df38688bf538"
    "de8fd638d50002386e213bb8acda18b931e564b953be9db90c7fa7b915c1a0b94e9084b9745b73b914a46cb9"
    "b83e8cb94a33a7b92895d1b9ffdfd0b9aa0dbbb9cb4181b9c0ee0ab97b83b3b7ea30a837af367638cbc08338"
    "f5d0793866dd46387ad5843808b6bf38a9b6233980c16139dae59d39415db8392d6cd33968c6d8392f9ee239"
    "eb01e4394a14f8391077073a71351b3a95882c3acae53f3a4882493a00724b3a347a423a3e843b3a2ef0333a"
    "46fe343aa17b373ac4fd403a9953433abfae493a06114d3aa498533a6552593a20a3623a23046a3a5c69723a"
    "2649713a9208763a51aa713a5fc1713af8d86e3a4523713acce5733a277d7b3abc567e3ae2b37f3a3ab6753a"
    "f13b683ab3794e3a2724353a55cf1a3aa309083a7b79f7395145f4396f05ef39b013e9391724d739228ac539"
    "cecaa73976559a399dd88b3960ec8b39bfa96b3922fd2839c6154b38c763a6b8f1d66ab9d8c1a8b90d42c9b9"
    "4f61c0b9e57cb3b972ef80b94c523eb9342809b910dc04b9429afeb84be82eb9a7ae62b90ca792b9029d99b9"
    "dd1c8bb9512267b9e15a39b9c2b8edb8e32797b89ec5fbb7fe4dd6b781de95b7452142b8b3bbbeb8433830b9"
    "82ce80b9d840abb92d49c6b9bc0bd2b9c924cdb95500c2b9f7b5adb979d0a6b96d49a6b9555eb2b9f448bbb9"
    "338ad7b939a3fdb9457118bad9bf2dba66a741ba349d4fba5ac95dbacfb763ba7a296dba85cc6dbaee626bba"
    "5bf65aba05924abac55936bac5ed2bbafba122ba449425bae7a028ba83fd2cbadd8f22ba484a15ba1966fbb9"
    "bf50d9b96e6ab8b954dfafb9c71aa9b94302abb9cc179bb92a9d92b9e63f55b975b505b9394888b7779e9738"
    "cb5d3539f662743924eb9839e25f97395aa69c391d8497399d7a9b39d76a9139b6e49139834d83399b5d6739"
    "9f8b1839d2b69c38f65938b8764700b9ffdf50b930e75fb9452a7eb9441a81b9823a8bb9ee2f95b96d7fabb9"
    "aa58b3b9b9eeb5b91465abb91787a5b9026794b9d00390b93f8b7cb998cf62b911f838b9606630b99cd32db9"
    "664951b9231762b9122387b972128eb9426296b91c998ab9e9266cb91cf21cb9349dcfb8cd961db8ae73d4b6"
    "3e409c3710488fb601c0a6b7e3afd5b7a0b188b6141a333781de1538d9bf2d3764440bb8d46e07b98d1062b9"
    "e201a7b902a6d5b9ad2f01ba02fb09ba4c6c0fba019f14babb4123ba6ca433ba6a6b4bbab2d260bab5ef7cba"
    "3c2185baa3ef82bab35870baf84957ba1b1c37baeac41dba3bd807ba2d5c0aba567d15ba24bc20bac1d917ba"
    "f67309ba2b46e3b914d1b5b98f0c6cb9f62811b9cfa79ab8adc5a5b8722ec2b80135edb83fa0efb8f6f6e9b8"
    "70cd6eb869ecc837e53814391ac27039eb79a53933fbbf39bf9bd1394369d7395137da397bdcc539e4b4b339"
    "6e34b3398b70cd39e585ef391c500d3a71d01d3a1c942c3af2fa2b3a5ecf233a94cc173ae92b163acb331b3a"
    "b8cd233adb48203a822e203ad9cb183ad7fe063ac4c9ea39d387d8399c98ca39ba22c039784cc6390830e439"
    "436c063a608e1b3a7500323a8243473a8db74f3ac20f513afb514c3a03c5383abee41a3af41bf239f744c539"
    "b53da4390b949a390177a939f2fcda39c6d6093ab916213ada872d3aceb72f3a7594273afdc5173acbdc033a"
    "b855e239c8f0c239642aba39a116ba39c251c139590dc9390858cf39926bc439d67aa63911da8939bbc25439"
    "4b2312398a80e2384e13e538fa7b3239b8d281397130bd39756eeb393b44123a71722d3ad139493a4431573a"
    "2c8f603a98cf623a7c69623a6f635f3af0f26a3a89f5743a1518843a4e39873a9b1e8c3aa3b28a3a198a883a"
    "ee837d3a02ea743a1eeb773afda4853ae28e8f3ac649a13a7d2fb33a34d1bf3a49ecbe3a4bb9b63a358ba53a"
    "c60c8f3ae871643aa3a6393a69b4143a7baffc39d75eda3929dece39fe09b739dc09933972c237390ab2c938"
    "f03b34383fa0ef3736fca7b50a2a8b37787431b7b4099ab8267f76b9901fe4b92bc531ba8bff64ba36b888ba"
    "eb1293baabb293ba9ef788ba2bd57ababef463ba637761ba993972ba21d589bafc7095bad3709cbabc469bba"
    "2ba997ba977d8fba44ca90ba12e196ba8b4da6ba0ffab3baa523c1bade09c7bae14eceba4219cdba5151c5ba"
    "6bb2b3bab39fa4ba5e9e96baa2f88aba7d4984ba692e85ba728a83ba571a7bbae00c5ebac26d41bacd961dba"
    "cf4e08bafdc9f5b908190eba2cd829ba000d4eba1dca65baf9d673ba73bb5eba3d0539bacc0901ba6b5bb6b9"
    "78e977b9c8576fb9323c7cb9f7b5adb9f9f7d1b9ee6ed6b95ced9eb9dbd02ab9662d1d3883c727392b336b39"
    "43601b3981de95b755bca2b9a68d1cba705a57ba80265fba67a546bae3a619ba557ae6b9b0689db9abdc93b9"
    "3f97b3b9e6f906ba59ec36ba772d63ba2fc16fba649166ba383e4cba3a7e41bac4623ebae5a64dbac47058ba"
    "40c65fbaecc256ba569949ba56552aba9e840bba17c6e6b980c1e1b94db7efb9538cf6b985abdbb9ffaea9b9"
    "bfa96bb984ed17b92fe09eb81082f2b77d594d386de6d73821251439b4e12e39929c6b39babb933995b7a439"
    "29419d39ff6a8a3932178c39a496a439ed04c739c9c6dc393b04d139279caa3973ad44397ecf13b7f8df7bb9"
    "7097e9b974c51abacfae27ba12e823ba85b517ba151f11ba1e3212baa4ab17badb4820ba7e7830bab3f850ba"
    "71d47bba439d93ba999ca6ba06e7b2baaa1bbbba249bc2ba9e9bc7ba641ecfbab517cebafd54c9baf30dbeba"
    "e71ab3ba907ba5ba5a7097baead088bad50082baa39c7dba479c80ba48ff82ba00f88cba3c1a92ba22fb93ba"
    "20d091ba48af92babd4b93ba004897babd8198ba32c79bbaee819aba0d2695ba904586bacf3666ba50d935ba"
    "2ebf0cbaa76ac3b9beb5a2b9a15fb7b993d0f5b9e84716bae53f21ba08190eba8a14d8b913e14ab917661338"
    "35f08839f443dd397e47093a6204163a1864183a340c093ad821fc396f50e7393e21ed39e3aaf7399d570e3a"
    "46a5223a8642343a650e3a3a2127433aa686433a195d3f3afa16353ace36323a9ca4353aa1cb413a99244b3a"
    "3438523a89294b3a01c7333af24a023a52c09839e22992383475e4b8580688b9f510bbb905b5d7b979d9e2b9"
    "873bdbb9b95ac0b9e201a7b9b0fc92b91540a3b97cdacab9d7e206bae0681fbac5092cba0d761fbade7f0dba"
    "68b3e0b96c159cb9f03b34b96491e6b803d1a3b8c8b181b882b42fb8a855d0b6f3d2f438641ca0390ac50d3a"
    "cc4f4f3a40a1893a0c3ba23a742ab23a51e5ba3a5362c23acf1acc3af232e03a575f003b0ed2143b23c5283b"
    "cc623a3b8c8a453ba7494b3bcf134c3b487b493bf591453b168b423b0919423bd34a463ba39a4e3bf5695a3b"
    "210d653b6ef9693b224f623be97d4f3bf34a363bd9161e3b248d0e3bacbe0b3b0f30123b0a591d3bf3ff233b"
    "99f3233bd9821b3b92980d3bbdadfb3a4eebdf3a4866c93af448bb3a3fb1b83a9f49c23ab1cdce3a34edd93a"
    "dec5db3a71fad13afe88b93a63cc953a5cda5a3afd590d3a85138839146a0938d638eab8e00c5eb9f6f28bb9"
    "bffe9fb954ccb7b9aff2d6b91d2b05ba090b28ba6ef242bae5dc52ba294a59ba07fc59ba9e4b57baa82658ba"
    "c1325ebaa6a472bae53187baebe39aba914ab2badd9fd1ba3afff2ba2ccf07bb6d7811bbe0f514bb841510bb"
    "c72607bb2f11fabacdceebba8839e0ba7068d7baee75c9ba8bfdb5bac8689eba3be687ba77ae60bad35d3eba"
    "2b5927ba11fd16bad31212ba92ea12ba84810dba83b200baac8ac2b923985fb986735bb8b36be837a4832c38"
    "fa2b5c3852ad2038ec7c88b7f322cbb8f3de2bb955d856b9c7d86cb93eb562b9602b4db966182ab9937e3cb9"
    "265a86b9cbecccb9862d0dbabcfd37ba41c464bab08288baecb99aba376daabadc5bb2ba7016b8ba217ec0ba"
    "b6d1cdbaf2fcdaba457aeebac47502bb27ec0dbb831718bb1cdd1cbbcc8a18bbe5e60ebbbab8febae1e2ddba"
    "014fbebae924a3ba867192baaa278cba82a695ba8e21abba2119c3bae9c1d4ba7818d6ba1611c5ba7285a5ba"
    "156f81ba82d73cba5a040dbab963fcb965e8fdb96f1604ba2a830dbab38a17baf4fd0eba202002baefb7d3b9"
    "d1379ab9157d01b9be710338f9ac5939b0bfb439ee69f839e8760e3a76ba173a9a19143a012c313aff9d603a"
    "be86903a69deae3ad2e0d03aa189eb3abff4fd3aa976fc3a4621f63a6491e63a23fddc3a550edc3aaff2f03a"
    "f502073b50e5133b5457183bd7c81b3b24d6183b8b1e143ba9e50e3b5428133bdfc8173b5bd3193b95211a3b"
    "a9d9233b243d2b3bdd102d3b593c273b695d243b04781e3be6eb133b9c6c013bb7f2df3ae53fbb3ad10f953a"
    "824a543ab2141d3ad805c839aff2563982040638f1ae7fb76cfb4ab885b0b9b7f892a036d0f2fa3885f45839"
    "683e9a397ddfa839ec19ba3924b0b53917b8cc39428ce4391c3b1a3a4e34433a4410793a0eaa8f3a6d2fa13a"
    "fba8af3a560cc73a9636db3ae759f43a66ac053b130e143b4c1c1f3bb0db273b86c8293b85072a3b194f253b"
    "2985223b1e2b1f3b73671d3bb32c1a3bb483173babb2133b2fd2113b5edb0e3b16530e3b26c6103b0f4a173b"
    "0c861a3b98e01e3b61061e3bc1fa1c3b1d92173bac02113b3632063bd926f43aec35d43a4babb63ab05a9d3a"
    "7ee28b3a10377a3a7e88793a051d843a064c963ab657a93a2022cb3ac88df43a3db30c3b1d99173b2ab91f3b"
    "d272243b609c283bf02d273b7122233b61141e3b642f183bc8cd0e3b85dd023b911de93a55dfc93a3d2da43a"
    "bd3a7e3af2373e3a8ec10b3a9082b23975f9243908deaa376f5aa3b824be4fb9cd02a8b96734deb98dc306ba"
    "366125baad234abafe8a68bafb1d76ba858370ba35d866bacf655ebacf0061ba41fa69baefc882ba2f0197ba"
    "3879afbaaab6bdbad786c5ba333fc5ba6354baba097ea5babe0593baf87a7eba35e451ba393315ba595d9fb9"
    "2ca9b1377b62a13924f7033a07ec103af364073a6ea9f939d438023abe02fe39931bee39a81fcb3907069639"
    "886fe5389b06d0b8b615b9b9ab9828bafd3f88ba755ebcba1066f2ba3bbe0fbbbe5025bbc11d37bbd92b45bb"
    "130250bba1905ebbe92d6cbb3f5577bb6ab677bb689275bbbc276cbb645461bb809e54bb04d84abbabb442bb"
    "ebde3cbb13c530bb67db24bb21d516bb03c309bbb849f7baf34ce5ba5b69d8bada45d7bac229d6ba0b8adeba"
    "2c67dbba866ccebaaae5b5ba48a89fbafdfb82ba792b68ba35ae4cbab1e753ba64da63bac83b6fba17534fba"
    "254230bae0f507ba41ffc7b9dbd02ab91fa88cb8a92b6ab8d3f840b9460393b975a9ceb9a644d3b958fccbb9"
    "200860b9be4998b8a1374c357f7406b9d8fc8bb92618cab907d9ccb982afd1b9ad6c93b9a9f301b991648338"
    "724a7639baa10e3a4312743adc2cba3a1ca4f53af1d9193bfe152f3bf47e403b96a24b3b0309583b61225f3b"
    "3a64633b9a66623b6fa7643b9258663b57556b3b7097693b63e36b3bb6fb673be184603bd16f4e3bff153c3b"
    "0d6a273b4b9d1c3b4ddd113b0d9e0a3b2e3e023bef3b003bacc2f63aa295f03abb58df3a810fd73a6868ce3a"
    "6fa0d73abbafdc3af480ef3afe54fd3a6632083b7e55093b2d4e0a3bd10f083b1c490d3b80220e3b7f9e133b"
    "a325153b4f37193b24e4183be4c01e3bca3c233b94172a3b1d84313bff8d3e3bb24a493bca7b573beae75e3b"
    "3e34653ba153663b34cc6e3b7b72773bf432833b37d1893bcbe3903b83f6923b5058913b45b3883bf4017a3b"
    "6cb95a3be78d3d3b25631b3ba0fefd3a6d44c83a6bb2993a9b19483a5a56c639d35153b8f308fab9d4af77ba"
    "dcceafba7101dfbab504f0bafddcedba6b85d0ba8f40a8ba200f6dba9eb532bad6a211bab0b11aba368432ba"
    "67a068bae9958bba15269eba4a2c9abaf72d89bad6be45bab6b7c8b9e51029396c46433ac840b33a2bc7fa3a"
    "02d31e3b9d3d303bbb41303b1f0f1f3b552d0b3ba700e83a7b9fb33a2500743a5225163a538c7639370f20b8"
    "1c36bcb9f7d12dba8a4f87ba190bbaba1dc3f2ba76f00fbb90aa1dbb7c811ebb8cfb13bb337a01bb74dadbba"
    "3f16b6baa0bfa2ba5c369cba9bfd93ba8b0987ba3f1f72ba0b9649ba3dc119baca45dfb9d2aae5b94e5521ba"
    "81f56bbad08292bab77d99ba5e9474ba19e5fdb9170d01398aa84d3a793ec63ad6eb0e3b84d32c3bb3ff363b"
    "6fac353b8890293b0ddb1c3b9f9e103b17cb103bc726143b7164133b1b6c0d3b58c9023b630bd73a81229b3a"
    "6aff403af448bb3907a3c7b8dab625ba1737b5ba6df20ebb778439bbb93248bbb7c138bbe65011bba0cdbcba"
    "220b43ba0534dab9954dfdb9f93b71ba2d8dcbbae0cd0fbb1c362fbbfb5f3fbb3b093cbbd72d26bb142604bb"
    "69afb6ba645932badfdd3135f9b8103affcc583ab6d85a3a4d0c243a1c8f4e39a546ceb9d5b784ba0fe7d5ba"
    "bda910bb0af634bb0c3d51bb2ed662bbeb2969bbe99969bb6a8e65bb7da45fbb639159bba95355bb2e054ebb"
    "e44f43bbe35d36bb59802cbb199f22bbb99516bbcdd80dbb239b0ebbf87d13bb646c1dbb01c026bba07632bb"
    "30013ebb9fdd51bbca4c6cbb0aed85bb4e3294bb054e9ebb7cb0a3bb6b25a4bbe349a0bbccbf99bb2be68fbb"
    "260285bb4e3d72bb61085abb155045bb468b37bb014131bb330233bb170f3dbbbba14fbbb03b6ebb0ba889bb"
    "51209ebbbe5eb2bbb750c3bbc72eccbbbe7accbb482ac8bbdabec3bbc45bbebb17b7bbbb93c1bdbb1b46c4bb"
    "7b20cbbbafa7d1bbd598d5bb3416d6bb2a92d2bb0e39cebbea08cabb0760c6bb55f9c1bbb201bfbb278fbbbb"
    "fb36b6bb9db7adbb4112a6bb36a59dbbfe6c92bb7e7785bb3fc874bb558f66bbc3af65bb8a2972bb9a4e88bb"
    "210b9cbbc538b1bb61d8c3bbf1c1d0bb0443d1bb4bf5c4bb4c01b0bb7ca296bb78e977bb64674cbbd2e52ebb"
    "75ae1fbbbd6c18bbb51c12bb2ee704bb1e78e0ba7045b0ba1e1d85ba94ad68ba8ce693bad314dbba4e5c21bb"
    "a53f5bbb01e288bb0b879ebba551a8bb92eba3bbddfb92bb0d5070bb284332bba57cedba113a8fbad1d21cba"
    "95d3d8b9b03e03bacebe3cbab9b681ba763bafba6bd5dabaab30fcba67c60abb178018bbc4ef26bb369232bb"
    "c3b436bb561832bb79ec26bbd74919bbf51c0cbb238af9bad652d5ba91aab7ba51ffa5ba522ca3ba09eaafba"
    "6c02d8ba0c3408bb0de91cbbc1aa1fbb0cf00fbbb380dbbafd9f5bba99e05f39cdfb9a3a35dff33a8ef7103b"
    "f3ad113b76d8fa3af124ac3af85c1b3ac2e058b9785f8abae290f2ba86d61cbb57392abbbaaf28bb6c8119bb"
    "d90f04bb127efcbaac1011bb642a3abbd16f68bb20fe85bb97338ebb6ca284bbecbb56bb97ac14bb0bdf92ba"
    "ae73d4b6b92b483a716b863a98c17c3a270a643ab333803af3bdb33a5ac0073b17663a3b526b573b84d3463b"
    "839d0d3bf6f6693a97ac21bacbf608bb5b2c46bbb26656bb3b2c49bbcf492abbf29eeababd603aba9755be39"
    "ed31903abfebc13a7b33c33ac81d8c3ae69dc5395a048db98de647ba3ef589baa1d9a7ba7409d4ba3a911fbb"
    "6dcf81bb8552c9bb5f080cbcc8bd2ebca21543bc3e5841bcc2c022bc9f0ddbbbdc252dbb1801ca3a8642a73b"
    "162dec3b1b8bf43ba3adc63b84706b3b01912e3a8da4f1baf42750bb98db5abbf22931bb2ca2bebaaaa1b0b8"
    "373e983ad974013b7180203bdbc92a3bc2d71c3b82d2f83a6726de3a456a0b3bcbec4c3bd1b7863ba5b09c3b"
    "7e98973bcaaa5c3b5d78a63a0d4080ba7b3350bbd0e2b1bb62cbfbbb784c1fbc2a0d39bc715c44bc633d40bc"
    "8af830bcbaf91cbcfa8e10bc50ef11bc88dd1bbc13302abcadc130bcbc6f24bcdaceffbb31cf9fbb7a0b17bb"
    "f0d636bad8551ebab7e923bb0ea5bebbd1891fbc6e035bbc190f81bc585180bc14ac48bc4fdab9bb39ff3e3b"
    "9152433cea7c9d3ceea8bc3cb476b53c03688a3c061d113c939a70399e73e9bb97ed42bc82695fbcc3974dbc"
    "573e15bc98308fbb61f82ab8ff3b1f3b34f91d3b83c01a3ad0979fba0be8e8ba1e4c17ba334d453b9638fd3b"
    "8d8b483c3893803c70028e3c7629863c38a6543c682df83b58d2313ab970ebbb75be68bcc3d095bc8dcc94bc"
    "fafd67bc68e9ffbbc6edc5bab65e293b3b6d9b3bd6d9c13bf449cc3b7d7be33bcfcb103cef7a413c4bb4653c"
    "81906e3ccdb0643ca0dc5a3ce7ce513c9d23523cf576563cb2cf623c9ab7703c91cb813cf8dc943cda97ae3c"
    "e729bd3c8388b53ceb43993c9c2d6b3c05551e3cbbba9c3be2187d3aad0e23ba1a4daab88d42893ac7ba093b"
    "919ba63bbf161e3c9ead563ce050633cc717383c4a06eb3bd09d813bc908193b42bf8f3b5bdb2a3c97239a3c"
    "c8a6e23cf54f133d09fe2e3daa9e3f3dc1a83f3d2e53303daafb113d9767cd3c7f965e3c5d00b13b3413093b"
    "a068323b39a2d23b75f5153c45452b3cf11d6e3c9ac7953c29b8a93c7e97d53c83e1053d6817123d88510c3d"
    "7d91013d8ea4ea3c6690e13c94a4fb3c9e10183d43b1333d50753f3df886383d4a23263da6060c3d14fdea3c"
    "65b2e43c4d410b3d438b353d9d26643df362863d5b688c3d2d6b7d3d3d70433d660e053d0009843ce541d0ba"
    "f81414bcf6b2cabb2657f1ba99c49e3b191e743c994d9f3c58be4f3c44b0b2bbef28d0bc8f2224bd1f2037bd"
    "c8761ebd5c0dc1bc8dc07ebb68d0b53c449d473d28a67d3d5fb95a3d00ffa63c0cdc1dbd8fe9d8bdd1432abe"
    "2a5c4ebe10ce52be41f13abe65ff12be3f29d6bdfc3a95bd326c43bdea24f1bcfe5189bc23e50fbc69bc8bbb"
    "d86adfba0a41e1b9"
)
FRAME_BEGIN_RAW = _h("f000217a70750100005b640af7")
FRAME_ACK_RAW = _h("f000217a7075030000000000000000f7")
FRAME_LOADED_RAW = _h("f000217a70750100005b64140101f7")
FRAME_END_RAW = _h("f000217a70750100005b640bf7")
AMP_REQ_0 = _h("f000217a7058000000100000000000000000000000f7")
AMP_REQ_29 = _h("f000217a705800003a100000000000000000000000f7")
AMP_REP_0 = _h(
    "f000217a70580200001000000000000000020000205529452401095409141030620000000000000000000000"
    "0000000000000000000000000008080000000000000000000005143c20110300000000000000007807000000"
    "7f000000700f0000007e010000601f0000007c030000403f00000078070000007f000000700f0000007e0100"
    "00601f3264481123460c19326448112306000000000000000000000000000000000000f7"
)
AMP_REP_29 = _h(
    "f000217a705802003a1000000000000000020000205529452401095409141033600000000000000000000000"
    "0000000000000000000000000008080000000000000000000005143c20110300000000000000007807000000"
    "7f000000700f0000007e010000601f0000007c030000403f00000078070000007f000000700f0000007e0100"
    "00601f3264481123460c19326448112306000000000000000000000000000000000000f7"
)
AMP_TAIL = _h(
    "0201000000000000000014283c506400000000000000803f0000803f0000803f0000803f0000803f0000803f"
    "0000803f0000803f0000803f0000803f0000803f0000803f3232323232323232323232320000000000000000"
    "0000000000000000"
)


def _capture(path: Path) -> list:
    if not path.is_file():
        pytest.skip(f"external capture not found: {path}")
    return extract_midi(path)["messages"]


def _by_cmd(messages: list, cmd: int) -> list:
    return [m for m in messages if m.data[:5] == HEADER and m.data[5] == cmd]


def test_cmd04_15_14_requests_are_empty_read_requests():
    for raw, cmd in (
        (CMD04_REQUESTS_01, "04"),
        (CMD15_REQUESTS_01, "15"),
        (CMD14_REQUESTS_01, "14"),
    ):
        assert raw == HEADER + bytes([int(cmd, 16), 0x00]) + b"\xf7"
        assert len(raw) == 8
        info = parse_message(raw)
        assert info is not None
        assert info == {"cmd": cmd, "name": None, "op": "read_request", "payload": b""}


@pytest.mark.parametrize(
    ("frame", "payload", "raw_len", "midi_len", "payload_len"),
    [
        (CMD04_REPLY_01, PAYLOAD_04_01, 16, 8, 7),
        (CMD15_REPLY_01, PAYLOAD_15_01, 16, 8, 7),
        (CMD15_REPLY_04, PAYLOAD_15_04, 16, 8, 7),
        (CMD14_REPLY_01, PAYLOAD_14_01, 76, 68, 59),
        (CMD14_REPLY_04, PAYLOAD_14_04, 76, 68, 59),
    ],
)
def test_cmd04_15_14_replies_parse_as_op02_data(
    frame: bytes, payload: bytes, raw_len: int, midi_len: int, payload_len: int
) -> None:
    cmd = f"{frame[5]:02X}"
    assert frame[:5] == HEADER and frame[-1:] == b"\xf7"
    assert frame[5:7] == bytes([int(cmd, 16), 0x02])
    assert len(frame) == raw_len
    midi_payload = frame[7:-1]
    assert len(midi_payload) == midi_len
    assert len(payload) == payload_len
    assert unpack7(midi_payload) == payload
    assert pack7(payload) == midi_payload
    info = parse_message(frame)
    assert info == {"cmd": cmd, "name": None, "op": "data", "payload": payload}


def test_cmd04_15_14_golden_variants_and_headers():
    assert CMD04_REPLY_01 == CMD04_REPLY_04
    assert PAYLOAD_04_01 == PAYLOAD_04_04 == bytes([0x92, 0x11, 0x80, 0x06, 0, 0, 0])
    assert parse_message(CMD04_REPLY_01)["op"] == "data"
    # cmd 15: two variants that differ only in the first two bytes.
    assert PAYLOAD_15_01 == bytes([0x03, 0x85, 0, 0, 0, 0, 0])
    assert PAYLOAD_15_04 == bytes([0x82, 0x92, 0, 0, 0, 0, 0])
    assert PAYLOAD_15_01[2:] == PAYLOAD_15_04[2:] == bytes(5)
    assert CMD15_REPLY_01 != CMD15_REPLY_04
    assert (CMD15_REPLY_04[5], CMD15_REPLY_04[6]) == (0x15, 0x02)
    # cmd 14: 59-byte payload, two variants differing only at indexes 20 and 33.
    assert len(PAYLOAD_14_01) == len(PAYLOAD_14_04) == 59
    assert CMD14_REPLY_01[5:7] == bytes([0x14, 0x02])
    diffs = [i for i, (a, b) in enumerate(zip(PAYLOAD_14_01, PAYLOAD_14_04, strict=True)) if a != b]
    assert diffs == [20, 33]
    assert (PAYLOAD_14_01[20], PAYLOAD_14_04[20]) == (0x18, 0x1C)
    assert (PAYLOAD_14_01[33], PAYLOAD_14_04[33]) == (0x00, 0x01)
    assert sum(x != y for x, y in zip(PAYLOAD_14_01, PAYLOAD_14_04, strict=True)) == 2


def test_ir_name_requests_golden_headers_and_ids():
    literals = {
        0: IR_REQ_0,
        1: IR_REQ_1,
        59: IR_REQ_59,
        60: IR_REQ_60,
        61: IR_REQ_61,
        119: IR_REQ_119,
    }
    for slot, raw in literals.items():
        assert len(raw) == 22
        info = user_ir.parse_ir_message(raw)
        assert info == {
            "op": 0x00,
            "slot": slot,
            "part": user_ir.PART_NAME_READ,
            "offset": 0,
            "total": 0,
            "data": b"",
        }
    # The capture asks for 0..119 interleaved as n, n+60 (the builder covers all 120 ids).
    assert IR_IDS == [x for n in range(60) for x in (n, n + 60)]
    assert IR_IDS[:6] == [0, 60, 1, 61, 2, 62]
    assert IR_IDS[2:6] == [1, 61, 2, 62]
    assert IR_IDS[-2:] == [59, 119]
    assert len(IR_IDS) == 120 and set(IR_IDS) == set(range(120))
    for slot in range(60):
        built = user_ir.name_request(slot)
        assert len(built) == 22
        info = user_ir.parse_ir_message(built)
        assert (info["op"], info["slot"], info["part"], info["offset"], info["total"]) == (
            0x00,
            slot,
            user_ir.PART_NAME_READ,
            0,
            0,
        )
        assert unpack7(built[7:-1]) == struct.pack("<BBHII", slot, 0, 4, 0, 0)
        if slot in literals:
            assert built == literals[slot]


def test_ir_name_request_builds_second_group_ids_seen_in_capture():
    assert user_ir.name_request(60) == IR_REQ_60
    assert user_ir.name_request(61) == IR_REQ_61
    assert user_ir.name_request(119) == IR_REQ_119
    for bad in (-1, 120, True, 1.5, "0", None):
        with pytest.raises(ValueError, match="0..119"):
            user_ir.name_request(bad)
    # Upload/write headers still accept only the 60 verified user slots.
    for bad in (-1, 60, 119):
        with pytest.raises(ValueError, match="0..59"):
            user_ir._header(bad, user_ir.PART_NAME_READ, 0, 0)


def test_ir_name_replies_golden_total36_and_bodies():
    literal_replies = {0: IR_REP_0, 1: IR_REP_1, 60: IR_REP_60, 119: IR_REP_119}
    for slot, raw in literal_replies.items():
        assert len(raw) == 63
        # High bit of the 7-bit stream is clear on the wire, terminated by F7.
        assert raw[:5] == HEADER and raw[5:7] == bytes([0x57, 0x02]) and raw[-1:] == b"\xf7"
        info = user_ir.parse_ir_message(raw)
        assert info is not None
        assert {
            "op": info["op"],
            "slot": info["slot"],
            "part": info["part"],
            "offset": info["offset"],
            "total": info["total"],
            "data_len": len(info["data"]),
        } == {"op": 2, "slot": slot, "part": 4, "offset": 0, "total": 36, "data_len": 36}
    loaded = user_ir.parse_ir_message(IR_REP_0)["data"]
    empty = user_ir.parse_ir_message(IR_REP_1)["data"]
    assert loaded == IR_BODY_LOADED and empty == IR_BODY_EMPTY
    assert len(IR_BODY_LOADED) == len(IR_BODY_EMPTY) == 36
    assert user_ir.decode_name_record(loaded) == {"loaded": True, "name": "OE_BritAlnico212"}
    assert user_ir.decode_name_record(empty) == {"loaded": False, "name": None}
    for slot in (1, 60, 119):
        assert user_ir.decode_name_record(
            user_ir.parse_ir_message(literal_replies[slot])["data"]
        ) == {
            "loaded": False,
            "name": None,
        }
    assert IR_BODY_LOADED == bytes([1, 0, 0, 0]) + b"OE_BritAlnico212".ljust(32, b"\x00")
    assert IR_BODY_EMPTY == bytes(4) + b"--------".ljust(32, b"\x00")
    assert user_ir.name_record("OE_BritAlnico212") == IR_BODY_LOADED
    assert IR_NAME_RECORD == IR_BODY_LOADED


def test_ir_impulse_golden_hash_and_float32_samples():
    impulse = IR_IMPULSE
    assert len(impulse) == user_ir.IMPULSE_BYTES == 8192
    assert hashlib.sha256(impulse).hexdigest() == IR_IMPULSE_SHA256
    assert impulse[:8].hex() == "ac98dc39b9f7f139"
    samples = struct.unpack("<2048f", impulse)
    assert len(samples) == user_ir.SAMPLES == 2048
    assert all(math.isfinite(value) for value in samples)
    assert min(samples) == pytest.approx(-0.20586419, abs=1e-7)
    assert max(samples) == pytest.approx(0.06855842, abs=1e-7)
    assert max(abs(value) for value in samples) == pytest.approx(0.20586419, abs=1e-7)
    assert samples[:5] == pytest.approx(
        [0.00042075, 0.00046152, 0.00049992, 0.00053347, 0.00055131], abs=1e-8
    )
    record = user_ir.name_record("OE_BritAlnico212")
    assert len(record) == user_ir.NAME_RECORD == 36
    assert record == IR_NAME_RECORD
    assert user_ir.decode_name_record(record) == {"loaded": True, "name": "OE_BritAlnico212"}


def test_ir_upload_messages_match_golden_frames_and_lengths():
    messages = user_ir.upload_messages(1, IR_IMPULSE, "OE_BritAlnico212")
    assert len(messages) == 1 + 61 + 1 + 2 == 65
    assert messages[0] == FRAME_BEGIN_RAW and len(messages[0]) == 13
    assert messages[1] == IR_WRITE_FIRST and len(messages[1]) == 178
    assert messages[60] == IR_WRITE_LAST and len(messages[60]) == 178
    assert messages[61] == IR_WRITE_TAIL and len(messages[61]) == 59
    assert messages[62] == IR_WRITE_NAME and len(messages[62]) == 63
    assert messages[63] == FRAME_LOADED_RAW and len(messages[63]) == 15
    assert messages[64] == FRAME_END_RAW and len(messages[64]) == 13

    impulse_messages = messages[1:62]
    parsed = [user_ir.parse_ir_message(raw) for raw in impulse_messages]
    assert all(info["op"] == 1 and info["slot"] == 1 for info in parsed)
    assert [info["part"] for info in parsed] == [user_ir.PART_IMPULSE] * 61
    assert [info["offset"] for info in parsed] == list(range(0, 8192, 136))
    assert [info["total"] for info in parsed] == [8192] * 61
    assert [len(info["data"]) for info in parsed] == [136] * 60 + [32]
    assert [len(raw) for raw in impulse_messages] == [178] * 60 + [59]
    assert b"".join(info["data"] for info in parsed) == IR_IMPULSE
    assert (
        hashlib.sha256(b"".join(info["data"] for info in parsed)).hexdigest() == IR_IMPULSE_SHA256
    )

    name = user_ir.parse_ir_message(messages[62])
    assert (name["op"], name["slot"], name["part"], name["offset"], name["total"]) == (
        1,
        1,
        user_ir.PART_NAME_WRITE,
        0,
        user_ir.NAME_RECORD,
    )
    assert len(name["data"]) == 36 and name["data"] == IR_NAME_RECORD
    assert user_ir.decode_name_record(name["data"]) == {
        "loaded": True,
        "name": "OE_BritAlnico212",
    }


def test_ir_ack_frames_golden_headers():
    expected = {
        IR_ACK_FIRST: (1, user_ir.PART_IMPULSE, 0, 8192),
        IR_ACK_LAST_IMPULSE: (1, user_ir.PART_IMPULSE, 8160, 8192),
        IR_ACK_NAME: (1, user_ir.PART_NAME_WRITE, 0, 36),
    }
    for raw, header in expected.items():
        assert len(raw) == 22
        assert raw[:7] == HEADER + bytes([0x57, 0x03]) and raw[-1:] == b"\xf7"
        info = user_ir.parse_ir_message(raw)
        assert info is not None
        assert (info["op"], info["slot"], info["part"], info["offset"], info["total"]) == (
            0x03,
            *header,
        )
        assert info["data"] == b""
    assert len(IR_ACK_FIRST) == len(IR_ACK_LAST_IMPULSE) == len(IR_ACK_NAME) == 22


def test_cmd75_frames_golden_raw_bytes_and_lengths():
    assert len(FRAME_BEGIN_RAW) == 13 and len(FRAME_END_RAW) == 13
    assert len(FRAME_LOADED_RAW) == 15 and len(FRAME_ACK_RAW) == 16
    assert FRAME_BEGIN_RAW == HEADER + bytes([0x75, 0x01, 0x00, 0x00, 0x5B, 0x64, 0x0A, 0xF7])
    assert FRAME_LOADED_RAW == HEADER + bytes(
        [0x75, 0x01, 0x00, 0x00, 0x5B, 0x64, 0x14, 0x01, 0x01, 0xF7]
    )
    assert FRAME_END_RAW == HEADER + bytes([0x75, 0x01, 0x00, 0x00, 0x5B, 0x64, 0x0B, 0xF7])
    assert FRAME_ACK_RAW == HEADER + bytes([0x75, 0x03]) + bytes(8) + b"\xf7"
    assert FRAME_BEGIN_RAW[5:7] == bytes([0x75, 0x01])
    assert FRAME_ACK_RAW[5:7] == bytes([0x75, 0x03])
    assert FRAME_ACK_RAW[7:-1] == bytes(8)
    # cmd 75 carries raw bytes, not a 7-bit packed payload: the bytes are literal.
    assert user_ir.FRAME_BEGIN == bytes([0, 0, 0x5B, 0x64, 0x0A])
    assert user_ir.FRAME_END == bytes([0, 0, 0x5B, 0x64, 0x0B])
    assert user_ir.frame_loaded(1) == bytes([0, 0, 0x5B, 0x64, 0x14, 0x01, 0x01])
    assert user_ir.frame_message(user_ir.FRAME_BEGIN) == FRAME_BEGIN_RAW
    assert user_ir.frame_message(user_ir.frame_loaded(1)) == FRAME_LOADED_RAW
    assert user_ir.frame_message(user_ir.FRAME_END) == FRAME_END_RAW


def test_user_amp_requests_golden_headers_and_lengths():
    assert user_amp.name_request(0) == AMP_REQ_0 and len(AMP_REQ_0) == 22
    assert user_amp.name_request(29) == AMP_REQ_29 and len(AMP_REQ_29) == 22
    for slot in range(user_amp.USER_AMP_SLOTS):
        raw = user_amp.name_request(slot)
        assert len(raw) == 22
        assert raw[:5] == HEADER and raw[5:7] == bytes([0x58, 0x00]) and raw[-1:] == b"\xf7"
        assert unpack7(raw[7:-1]) == struct.pack("<BBHII", 0, slot, 4, 0, 0)
        info = user_amp.parse_amp_message(raw)
        assert (info["op"], info["slot"], info["part"], info["offset"], info["total"]) == (
            0x00,
            slot,
            user_amp.PART_NAME_READ,
            0,
            0,
        )
        assert info["data"] == b""


def test_user_amp_replies_golden_names_and_shared_96_byte_tail():
    for raw, slot, name in ((AMP_REP_0, 0, "USER AMP 01"), (AMP_REP_29, 29, "USER AMP 30")):
        assert len(raw) == 168
        assert raw[:5] == HEADER and raw[5:7] == bytes([0x58, 0x02]) and raw[-1:] == b"\xf7"
        info = user_amp.parse_amp_message(raw)
        assert (info["op"], info["slot"], info["part"], info["offset"], info["total"]) == (
            0x02,
            slot,
            user_amp.PART_NAME_READ,
            0,
            128,
        )
        assert len(info["data"]) == user_amp.RECORD_BYTES == 128
        assert info["data"][:32] == name.encode("ascii").ljust(32, b"\x00")
        assert info["data"][32:] == AMP_TAIL
        assert user_amp.decode_name_record(info["data"]) == {"name": name}
    assert len(AMP_TAIL) == 96
    # Rebuild all 30 golden replies: header 00 <slot> 04 00.., 128-byte record, shared tail.
    for slot in range(user_amp.USER_AMP_SLOTS):
        name = f"USER AMP {slot + 1:02d}"
        header = struct.pack("<BBHII", 0, slot, 4, 0, 128)
        record = name.encode("ascii").ljust(32, b"\x00") + AMP_TAIL
        frame = HEADER + bytes([0x58, 0x02]) + pack7(header + record) + b"\xf7"
        assert len(frame) == 168
        info = user_amp.parse_amp_message(frame)
        assert info["op"] == 2 and info["slot"] == slot and info["part"] == 4
        assert info["offset"] == 0 and info["total"] == 128 and len(info["data"]) == 128
        assert user_amp.decode_name_record(info["data"]) == {"name": name}
        if slot == 0:
            assert frame == AMP_REP_0
        if slot == 29:
            assert frame == AMP_REP_29


@pytest.mark.parametrize(
    ("frame", "payload", "raw_len", "midi_len"),
    [
        (CMD04_REPLY_01, PAYLOAD_04_01, 16, 8),
        (CMD15_REPLY_01, PAYLOAD_15_01, 16, 8),
        (CMD15_REPLY_04, PAYLOAD_15_04, 16, 8),
        (CMD14_REPLY_01, PAYLOAD_14_01, 76, 68),
        (CMD14_REPLY_04, PAYLOAD_14_04, 76, 68),
    ],
)
def test_cmd04_15_14_replies_repackage_to_exact_midi_bytes(
    frame: bytes, payload: bytes, raw_len: int, midi_len: int
) -> None:
    # Golden check of lengths and payload bytes independent of parse_message.
    assert len(frame) == raw_len
    assert len(frame[7:-1]) == midi_len
    assert unpack7(frame[7:-1]) == payload
    assert frame == HEADER + frame[5:7] + pack7(payload) + b"\xf7"


def test_capture_01_cmd04_15_14_match_literals():
    messages = _capture(CAPTURE_01)
    assert len(messages) == 11589
    for cmd, reply, request in (
        (0x04, CMD04_REPLY_01, CMD04_REQUESTS_01),
        (0x15, CMD15_REPLY_01, CMD15_REQUESTS_01),
        (0x14, CMD14_REPLY_01, CMD14_REQUESTS_01),
    ):
        selected = _by_cmd(messages, cmd)
        assert [m.data for m in selected if m.direction == "to_device"] == [request, request]
        assert [m.data for m in selected if m.direction == "from_device"] == [reply, reply]
        payload = parse_message(reply)["payload"]
        assert len(payload) == len(unpack7(reply[7:-1]))


def test_capture_01_cmd58_two_passes_share_names_and_tail():
    messages = _capture(CAPTURE_01)
    selected = _by_cmd(messages, 0x58)
    requests = [m.data for m in selected if m.direction == "to_device"]
    replies = [m.data for m in selected if m.direction == "from_device"]
    assert len(requests) == len(replies) == 60
    assert [user_amp.parse_amp_message(raw)["slot"] for raw in requests] == list(range(30)) * 2
    assert requests == [user_amp.name_request(slot) for slot in range(30)] * 2
    infos = [user_amp.parse_amp_message(raw) for raw in replies]
    assert [info["slot"] for info in infos] == list(range(30)) * 2
    assert all(info["total"] == 128 and len(info["data"]) == 128 for info in infos)
    assert {info["data"][32:] for info in infos} == {AMP_TAIL}
    assert [user_amp.decode_name_record(info["data"])["name"] for info in infos] == [
        f"USER AMP {slot + 1:02d}" for slot in range(30)
    ] * 2


def test_capture_04_matches_literal_golden_frames():
    messages = _capture(CAPTURE_04)
    assert len(messages) == 5812
    for cmd, reply, request in (
        (0x04, CMD04_REPLY_04, CMD04_REQUESTS_04),
        (0x15, CMD15_REPLY_04, CMD15_REQUESTS_04),
        (0x14, CMD14_REPLY_04, CMD14_REQUESTS_04),
    ):
        selected = _by_cmd(messages, cmd)
        assert [m.data for m in selected if m.direction == "to_device"] == [request]
        assert [m.data for m in selected if m.direction == "from_device"] == [reply]

    ir = _by_cmd(messages, 0x57)
    assert len(ir) == 364
    requests = [m for m in ir if m.direction == "to_device" and m.data[6] == 0x00]
    replies = [m for m in ir if m.direction == "from_device" and m.data[6] == 0x02]
    writes = [m for m in ir if m.direction == "to_device" and m.data[6] == 0x01]
    acks = [m for m in ir if m.direction == "from_device" and m.data[6] == 0x03]
    assert (len(requests), len(replies), len(writes), len(acks)) == (120, 120, 62, 62)
    assert all(len(m.data) == 22 for m in requests)
    assert [user_ir.parse_ir_message(m.data)["slot"] for m in requests] == IR_IDS
    for m in requests:
        info = user_ir.parse_ir_message(m.data)
        assert (info["op"], info["part"], info["offset"], info["total"]) == (0, 4, 0, 0)
        slot = info["slot"]
        expected = HEADER + bytes([0x57, 0x00]) + pack7(struct.pack("<BBHII", slot, 0, 4, 0, 0))
        assert m.data == expected + b"\xf7"
        if slot < 60:
            assert m.data == user_ir.name_request(slot)
    literal_requests = {
        0: IR_REQ_0,
        1: IR_REQ_1,
        59: IR_REQ_59,
        60: IR_REQ_60,
        61: IR_REQ_61,
        119: IR_REQ_119,
    }
    assert {
        user_ir.parse_ir_message(m.data)["slot"]: m.data
        for m in requests
        if user_ir.parse_ir_message(m.data)["slot"] in literal_requests
    } == literal_requests

    assert all(len(m.data) == 63 for m in replies)
    infos = [user_ir.parse_ir_message(m.data) for m in replies]
    assert [info["slot"] for info in infos] == IR_IDS
    assert all(
        (info["op"], info["part"], info["offset"], info["total"], len(info["data"]))
        == (2, 4, 0, 36, 36)
        for info in infos
    )
    decoded = [user_ir.decode_name_record(info["data"]) for info in infos]
    assert [d for d in decoded if d["loaded"]] == [{"loaded": True, "name": "OE_BritAlnico212"}]
    assert decoded[0] == {"loaded": True, "name": "OE_BritAlnico212"}
    assert decoded[1:] == [{"loaded": False, "name": None}] * 119
    assert infos[0]["data"] == IR_BODY_LOADED and infos[1]["data"] == IR_BODY_EMPTY
    literal_replies = {0: IR_REP_0, 1: IR_REP_1, 60: IR_REP_60, 119: IR_REP_119}
    assert {
        info["slot"]: m.data
        for info, m in zip(infos, replies, strict=True)
        if info["slot"] in literal_replies
    } == literal_replies

    parsed_writes = [user_ir.parse_ir_message(m.data) for m in writes]
    assert [len(m.data) for m in writes] == [178] * 60 + [59, 63]
    assert [info["slot"] for info in parsed_writes] == [1] * 62
    assert [info["part"] for info in parsed_writes] == [1] * 61 + [3]
    assert [len(info["data"]) for info in parsed_writes] == [136] * 60 + [32, 36]
    assert [info["offset"] for info in parsed_writes[:61]] == list(range(0, 8192, 136))
    assert [info["total"] for info in parsed_writes[:61]] == [8192] * 61
    assert (parsed_writes[61]["offset"], parsed_writes[61]["total"]) == (0, 36)
    assert writes[0].data == IR_WRITE_FIRST and writes[59].data == IR_WRITE_LAST
    assert writes[60].data == IR_WRITE_TAIL and writes[61].data == IR_WRITE_NAME
    impulse = b"".join(info["data"] for info in parsed_writes[:61])
    assert impulse == IR_IMPULSE
    assert len(impulse) == 8192
    assert hashlib.sha256(impulse).hexdigest() == IR_IMPULSE_SHA256
    name_data = parsed_writes[61]["data"]
    assert name_data == IR_NAME_RECORD
    assert user_ir.decode_name_record(name_data) == {
        "loaded": True,
        "name": "OE_BritAlnico212",
    }

    # Every byte NUX Audio sent to upload U62 equals upload_messages in order.
    built = user_ir.upload_messages(1, impulse, "OE_BritAlnico212")
    sent = [
        m.data
        for m in messages
        if m.direction == "to_device" and m.data[:7] in (HEADER + b"\x57\x01", HEADER + b"\x75\x01")
    ]
    assert len(sent) == len(built) == 65
    assert sent == built

    # 62 acks carry exactly the headers of the 62 writes, in order.
    assert all(len(m.data) == 22 for m in acks)
    ack_infos = [user_ir.parse_ir_message(m.data) for m in acks]
    assert all(info["op"] == 3 and info["data"] == b"" for info in ack_infos)
    write_headers = [
        (info["slot"], info["part"], info["offset"], info["total"]) for info in parsed_writes
    ]
    ack_headers = [
        (info["slot"], info["part"], info["offset"], info["total"]) for info in ack_infos
    ]
    assert ack_headers == write_headers
    assert acks[0].data == IR_ACK_FIRST
    assert acks[60].data == IR_ACK_LAST_IMPULSE and acks[61].data == IR_ACK_NAME

    # cmd 75: three raw to_device frames and their three identical acks.
    frames = _by_cmd(messages, 0x75)
    assert len(frames) == 6
    to_device = [m.data for m in frames if m.direction == "to_device"]
    from_device = [m.data for m in frames if m.direction == "from_device"]
    assert to_device == [FRAME_BEGIN_RAW, FRAME_LOADED_RAW, FRAME_END_RAW]
    assert from_device == [FRAME_ACK_RAW] * 3
    assert len(frames[0].data) == 13 and len(frames[2].data) == 15
    assert len(frames[4].data) == 13 and len(frames[1].data) == 16

    amps = _by_cmd(messages, 0x58)
    amp_requests = [m.data for m in amps if m.direction == "to_device"]
    amp_replies = [m.data for m in amps if m.direction == "from_device"]
    assert len(amp_requests) == len(amp_replies) == 30
    assert amp_requests == [user_amp.name_request(slot) for slot in range(30)]
    assert amp_requests[0] == AMP_REQ_0 and amp_requests[29] == AMP_REQ_29
    assert amp_replies[0] == AMP_REP_0 and amp_replies[29] == AMP_REP_29
    amp_infos = [user_amp.parse_amp_message(m.data) for m in amps]
    assert [info["slot"] for info in amp_infos if info["op"] == 2] == list(range(30))
    reply_infos = [info for info in amp_infos if info["op"] == 2]
    assert all(
        (info["part"], info["offset"], info["total"], len(info["data"])) == (4, 0, 128, 128)
        for info in reply_infos
    )
    assert [user_amp.decode_name_record(info["data"])["name"] for info in reply_infos] == [
        f"USER AMP {slot + 1:02d}" for slot in range(30)
    ]
    assert {info["data"][32:] for info in reply_infos} == {AMP_TAIL}
