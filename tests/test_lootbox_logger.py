# coding=utf-8
"""Engine-free regression tests. Run with Python 2.7, not Python 3."""
import imp
import json
import os
import sys
import types
import unittest


SOURCE = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', 'WOTSTAT',
                                    'res', 'scripts', 'client', 'gui', 'mods', 'wot_stat'))


def module(name, **attributes):
    result = sys.modules.get(name)
    if result is None:
        result = types.ModuleType(name)
        result.__path__ = []
        sys.modules[name] = result
        if '.' in name:
            parent, child = name.rsplit('.', 1)
            setattr(module(parent), child, result)
    result.__dict__.update(attributes)
    return result


class Object(object):
    def __init__(self, **attributes):
        self.__dict__.update(attributes)


class Event(object):
    def __iadd__(self, handler):
        return self


class Hooks(object):
    def __getattr__(self, name):
        result = Event()
        setattr(self, name, result)
        return result


class Box(object):
    def __init__(self, boxId=400091, tag='ny_2027_big'):
        self.boxId, self.tag = boxId, tag

    def getID(self):
        return self.boxId

    def getType(self):
        return self.tag


class Tokens(object):
    def getLootBoxByID(self, boxId):
        return Box(boxId, 'ny_2027_big' if boxId == 400091 else 'another_box')

    def getLootBoxByTokenID(self, tokenId):
        return self.getLootBoxByID(int(tokenId.split(':')[1]))


def load_logger():
    module('typing', List=list)
    module('constants', LOOTBOX_TOKEN_PREFIX='lootBox:', AUTH_REALM='TEST',
           PREMIUM_ENTITLEMENTS=Object(ALL_TYPES=['premium', 'premium_plus', 'premium_vip']))
    module('nations', NAMES=[])
    module('gui.goodies.goodie_items', PersonalVehicleDiscount=type('Discount', (object,), {}))
    module('gui.server_events.awards_formatters', BATTLE_BONUS_X5_TOKEN='battle_bonus_x5',
           CREW_BONUS_X3_TOKEN='crew_bonus_x3')
    currency = Object(CREDITS='credits', GOLD='gold', FREE_XP='freeXP', CRYSTAL='crystal',
                      EVENT_COIN='eventCoin', BPCOIN='bpcoin', EQUIP_COIN='equipCoin')
    module('gui.shared.money', Currency=currency,
           Money=Object(makeFromMoneyTuple=lambda value: Object(gold=value[1])))
    module('gui.shared.utils.requesters.blueprints_requester', getUniqueBlueprints=lambda _: ({}, {}, 0))
    module('gui.shared.formatters.time_formatters', RentDurationKeys=Object(TIME='time', WINS='wins', BATTLES='battles', DAYS='days'))
    module('messenger.formatters.service_channel_helpers', getCustomizationItem=lambda *_: None)
    module('helpers', dependency=Object(descriptor=lambda _: None))
    module('skeletons.gui.shared', IItemsCache=object)
    module('skeletons.gui.goodies', IGoodiesCache=object)
    module('items', vehicles=Object(getVehicleType=lambda value: Object(name='test:vehicle')),
           ITEM_TYPES=Object(crewBook=1), tankmen=Object())
    module('wot_stat', __path__=[SOURCE])
    module('wot_stat.logger', __path__=[os.path.join(SOURCE, 'logger')])
    module('wot_stat.logger.loggers', __path__=[os.path.join(SOURCE, 'logger', 'loggers')])
    module('wot_stat.common', __path__=[os.path.join(SOURCE, 'common')])
    module('wot_stat.logger.wotHookEvents', wotHookEvents=Hooks())
    module('wot_stat.utils', print_log=lambda *_: None, print_warn=lambda *_: None, print_debug=lambda *_: None)
    # Fail tests on parser exceptions instead of reporting them to a live server.
    module('wot_stat.common.exceptionSending', with_exception_sending=lambda method: method)
    module('wot_stat.load_mod', config={})
    module('wot_stat.common.crossGameUtils', lootboxKeyPrefix=lambda: 'lb_key:',
           getLootboxKeyNameByID=lambda key: 'key_%s' % key,
           getLootboxKeyNameByTokenID=lambda token: 'key_%s' % token.split(':')[1],
           readClientServerVersion=lambda: ('test', 'test'),
           gamePublisher=lambda: 'LESTA', PUBLISHER=Object(LESTA='LESTA'))
    module('wot_stat.logger.eventLogger', eventLogger=Object(emit_event=lambda _: None))
    module('wot_stat.logger.utils', prepare_for_json=lambda value: value, setup_hangar_event=lambda _: None)
    imp.load_source('wot_stat.logger.events', os.path.join(SOURCE, 'logger', 'events.py'))
    return imp.load_source('wot_stat.logger.loggers.onLootboxLogger',
                           os.path.join(SOURCE, 'logger', 'loggers', 'onLootboxLogger.py'))


logger_module = load_logger()


class TokenCountsTest(unittest.TestCase):
    def setUp(self):
        self.logger = logger_module.OnLootboxLogger()
        self.logger.itemsCache = Object(items=Object(tokens=Tokens()))
        self.logger.goodiesCache = Object()

    def parse(self, tokens, mode='net', record_count=1, key=0):
        parsed = {}
        self.logger.parseTokens(parsed, {'tokens': tokens}, 400091, key, record_count, mode)
        return parsed

    def test_new_year_selector_is_scoped_to_known_unkeyed_ru_container(self):
        self.assertEqual('reward', logger_module.token_count_mode(Box(), 0))
        self.assertEqual('net', logger_module.token_count_mode(Box(), 1))
        for tag in ('wt_hunter', 'ny_2027_surprise', 'ny_2027_tanks', 'ny_2027_small'):
            self.assertEqual('net', logger_module.token_count_mode(Box(tag=tag), 0))
        original = logger_module.gamePublisher
        try:
            logger_module.gamePublisher = lambda: 'WARGAMING'
            self.assertEqual('net', logger_module.token_count_mode(Box(), 0))
        finally:
            logger_module.gamePublisher = original

    def test_new_year_response_uses_reward_quantity(self):
        events = []
        original = logger_module.eventLogger.emit_event
        logger_module.eventLogger.emit_event = events.append
        processor = Object(_LootBoxOpenProcessor__lootBox=Box(),
                           _LootBoxOpenProcessor__count=1, _LootBoxOpenProcessor__keyID=0)
        try:
            self.logger.on_response(processor, 0, {'bonus': [{'tokens': {'lootBox:400091': {'count': 8}}}]})
        finally:
            logger_module.eventLogger.emit_event = original
        self.assertEqual(1, len(events))
        self.assertEqual([('ny_2027_big', 8)], events[0].parsed['lootboxesTokens'])

    def test_keyed_response_keeps_legacy_box_and_key_compensation(self):
        events = []
        original = logger_module.eventLogger.emit_event
        logger_module.eventLogger.emit_event = events.append
        processor = Object(_LootBoxOpenProcessor__lootBox=Box(),
                           _LootBoxOpenProcessor__count=1, _LootBoxOpenProcessor__keyID=7)
        try:
            self.logger.on_response(processor, 0, {'bonus': [{'tokens': {
                'lootBox:400091': {'count': 2}, 'lb_key:7': {'count': 0}}}]})
        finally:
            logger_module.eventLogger.emit_event = original
        self.assertEqual([('key_7', 1), ('ny_2027_big', 3)], sorted(events[0].parsed['lootboxesTokens']))

    def test_user_reward_example_does_not_add_consumed_box(self):
        # User-provided bonus, not a claim that this test opened a real box.
        bonus = json.loads('{"tokens":{"ny27_mandarin":{"count":250,"expires":{"at":1830297600}},'
                           '"lootBox:400091":{"count":8,"expires":{"at":2524608000}}},'
                           '"gold":200,"premium_plus":3}')
        parsed = self.parse(bonus['tokens'], 'reward')
        self.assertEqual([('ny_2027_big', 8)], parsed['lootboxesTokens'])
        self.assertEqual([('ny27_mandarin', 250)], parsed['extraTokens'])
        self.assertEqual(8, bonus['tokens']['lootBox:400091']['count'])

    def test_legacy_net_delta_restores_consumed_box(self):
        self.assertEqual([('ny_2027_big', 9)], self.parse({'lootBox:400091': {'count': 8}})['lootboxesTokens'])
        self.assertEqual([], self.parse({'lootBox:400091': {'count': -1}})['lootboxesTokens'])
        self.assertEqual([('ny_2027_big', 1)], self.parse({'lootBox:400091': {'count': 0}})['lootboxesTokens'])

    def test_reward_count_one_stays_one(self):
        self.assertEqual([('ny_2027_big', 1)], self.parse({'lootBox:400091': {'count': 1}}, 'reward')['lootboxesTokens'])

    def test_other_box_is_never_compensated(self):
        for mode in ('net', 'reward'):
            self.assertEqual([('another_box', 3)], self.parse({'lootBox:400092': {'count': 3}}, mode)['lootboxesTokens'])

    def test_legacy_batch_uses_record_count(self):
        self.assertEqual([('ny_2027_big', 8)], self.parse({'lootBox:400091': {'count': 3}}, record_count=5)['lootboxesTokens'])

    def test_reward_batch_does_not_use_record_count(self):
        self.assertEqual([('ny_2027_big', 3)], self.parse({'lootBox:400091': {'count': 3}}, 'reward', record_count=5)['lootboxesTokens'])

    def test_used_key_delta_is_restored_for_both_box_count_modes(self):
        tokens = {'lb_key:7': {'count': 0}, 'lb_key:8': {'count': 2}}
        for mode in ('net', 'reward'):
            self.assertEqual([('key_7', 1), ('key_8', 2)], sorted(self.parse(tokens, mode, key=7)['lootboxesTokens']))

    def test_consumed_tokens_do_not_become_rewards(self):
        for mode in ('net', 'reward'):
            self.assertEqual([], self.parse({'lootBox:400091': {'count': -1}, 'lb_key:7': {'count': -1}}, mode, key=7)['lootboxesTokens'])

    def test_toy_compensation_is_kept_separate(self):
        parsed = {}
        self.logger.parseNewYearToys(parsed, {'tokens': {'ny27_mandarin': {'count': 500},
                    'lb_comp:ny27_mandarin:500:toy_1': {'count': 1}}})
        self.assertEqual([('toy_1', 'ny27_mandarin', 500)], parsed['compensatedToys'])

    def test_vehicle_compensation_is_not_a_second_vehicle(self):
        parsed = {}
        self.logger.parseVehicles(parsed, {'vehicles': [{123: {'customCompensation': (0, 100)}}]})
        self.assertEqual([], parsed['addedVehicles'])
        self.assertEqual([('test:vehicle', 'normal', 100)], parsed['compensatedVehicles'])

    def test_event_preserves_raw_bonus_and_existing_wire_contract(self):
        events = []
        original = logger_module.eventLogger.emit_event
        logger_module.eventLogger.emit_event = events.append
        bonus = {'tokens': {'lootBox:400091': {'count': 8}}}
        try:
            self.logger.got_rewards([bonus], 400091, 1, tokenCountMode='reward')
        finally:
            logger_module.eventLogger.emit_event = original
        self.assertEqual(1, len(events))
        event = events[0]
        expected = logger_module.OnLootboxOpen('ny_2027_big', 'ny_2027_big', True, 1, 'fixture', 0)
        expected.setup('', {}, True)
        self.assertEqual(set(expected.get_dict()), set(event.get_dict()))
        self.assertEqual([('ny_2027_big', 8)], event.parsed['lootboxesTokens'])
        self.assertEqual(bonus, json.loads(event.raw))
        self.assertEqual(1, event.recordBoxCount)

    def test_existing_wt_call_keeps_aggregate_net_delta_semantics(self):
        events = []
        original = logger_module.eventLogger.emit_event
        logger_module.eventLogger.emit_event = events.append
        try:
            self.logger.got_rewards([{'tokens': {'lootBox:400091': {'count': -5}}}],
                                    400091, 5, claim=False, rerollCount=2, recordBoxCount=5)
        finally:
            logger_module.eventLogger.emit_event = original
        self.assertEqual(1, len(events))
        self.assertEqual([], events[0].parsed['lootboxesTokens'])
        self.assertEqual(5, events[0].recordBoxCount)
        self.assertEqual(2, events[0].rerollCount)
        self.assertFalse(events[0].claimed)


if __name__ == '__main__':
    unittest.main()
