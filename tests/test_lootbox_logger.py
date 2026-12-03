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
    module('items', vehicles=Object(getVehicleType=lambda value: Object(name='test:stage_vehicle' if value == 456 else 'test:vehicle')),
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
context_module = sys.modules['wot_stat.logger.loggers.lootboxContext']


class Bonus(object):
    def __init__(self, name, value):
        self.name, self.value = name, value

    def getName(self):
        return self.name

    def getValue(self):
        return self.value

    def getVehicles(self):
        return [(Object(name=tag), {}) for tag in self.value]


class ContextBox(Box):
    def __init__(self):
        super(ContextBox, self).__init__()
        self.stage = 1
        self.frequency = 50
        self.limitName = 'main_reward'
        self.rotation = [{0: {'limitIDsMap': {'main_reward': [
            Bonus('vehicles', {456: {}}),
            Bonus('lootBoxToken', {'lootBox:400091': {'count': 3}})]}}}, {}, {}]

    def hasLootLists(self):
        return True

    def getCurrentRotationStage(self):
        return self.stage

    def getLootLists(self):
        return self.rotation

    def getBonusSlots(self):
        return {1: {'bonuses': [Bonus('vehicles', ['test:independent_vehicle'])], 'limitIDsMap': {}}}

    def getGuaranteedFrequency(self):
        return self.frequency

    def getGuaranteedFrequencyName(self):
        return self.limitName

    def getHistoryName(self):
        return 'test_history'


class ContextTokens(Tokens):
    def __init__(self):
        self.history = {'test_history': (0, {'main_reward': (0, 7, 0)}, 0, 0)}

    def getLootBoxesInfo(self):
        return {'history': self.history}


class OpeningContextTest(unittest.TestCase):
    def setUp(self):
        self.box = ContextBox()
        self.tokens = ContextTokens()
        self.logger = logger_module.OnLootboxLogger()
        self.logger.itemsCache = Object(items=Object(tokens=self.tokens))
        self.logger.goodiesCache = Object()
        self.processor = Object(_LootBoxOpenProcessor__lootBox=self.box,
                                _LootBoxOpenProcessor__count=1, _LootBoxOpenProcessor__keyID=0)
        self.events = []
        self.original_emit = logger_module.eventLogger.emit_event
        logger_module.eventLogger.emit_event = self.events.append

    def tearDown(self):
        logger_module.eventLogger.emit_event = self.original_emit

    def test_stage_and_counter_are_from_before_the_opening(self):
        self.logger.on_request(self.processor)
        self.box.stage = 2
        self.tokens.history['test_history'] = (1, {'main_reward': (0, 0, 0)}, 0, 1)
        self.logger.on_response(self.processor, 0, {'bonus': [{'gold': 100}]})
        event = self.events[0]
        self.assertEqual(1, event.lootboxStage)
        self.assertEqual(7, event.guaranteeAttemptsBefore)
        self.assertEqual('not_reached', event.guaranteeState)
        self.assertEqual(['test:stage_vehicle'], event.guaranteeVehicleTags)
        self.assertEqual(['ny_2027_big'], event.guaranteeLootboxTags)
        self.assertEqual(0, len(self.logger.openRequests))

    def test_threshold_is_not_labelled_as_a_forced_drop(self):
        self.tokens.history['test_history'] = (0, {'main_reward': (0, 49, 0)}, 0, 0)
        context = context_module.capture_context(self.box, self.tokens, 1)
        self.assertEqual('threshold', context['guaranteeState'])
        self.assertEqual(49, context['guaranteeAttemptsBefore'])

    def test_missing_active_limit_is_unknown_not_zero(self):
        self.tokens.history['test_history'] = (0, {'other_stage': (0, 7, 0)}, 0, 0)
        context = context_module.capture_context(self.box, self.tokens, 1)
        self.assertEqual(1, context['lootboxStage'])
        self.assertEqual('unknown', context['guaranteeState'])
        self.assertIsNone(context['guaranteeAttemptsBefore'])

    def test_missing_history_is_unknown(self):
        self.tokens.history.clear()
        self.assertEqual('unknown', context_module.capture_context(self.box, self.tokens, 1)['guaranteeState'])

    def test_real_zero_counter_is_known(self):
        self.tokens.history['test_history'] = (0, {'main_reward': (0, 0, 0)}, 0, 0)
        context = context_module.capture_context(self.box, self.tokens, 1)
        self.assertEqual('not_reached', context['guaranteeState'])
        self.assertEqual(0, context['guaranteeAttemptsBefore'])

    def test_mixed_batch_does_not_inherit_initial_or_final_stage(self):
        self.processor._LootBoxOpenProcessor__count = 2
        self.logger.on_request(self.processor)
        self.box.stage = 2
        self.logger.on_response(self.processor, 0, {'bonus': [{'gold': 100}, {'gold': 200}]})
        self.assertEqual(2, len(self.events))
        for event in self.events:
            self.assertEqual('batch', event.contextStatus)
            self.assertIsNone(event.lootboxStage)
            self.assertEqual('unknown', event.guaranteeState)
            self.assertEqual([], event.guaranteeVehicleTags)
            self.assertEqual([], event.guaranteeLootboxTags)

    def test_aggregate_bonus_cannot_look_like_a_single_opening(self):
        context = context_module.capture_context(self.box, self.tokens, 1)
        result = context_module.context_for_rewards(context, 2, 1, 2)
        self.assertEqual('batch', result['contextStatus'])
        self.assertIsNone(result['lootboxStage'])

    def test_response_without_request_does_not_read_final_cache(self):
        self.logger.on_response(self.processor, 0, {'bonus': [{'gold': 100}]})
        self.assertEqual('unknown', self.events[0].contextStatus)
        self.assertIsNone(self.events[0].lootboxStage)
        self.assertEqual('unknown', self.events[0].guaranteeState)

    def test_retry_replaces_snapshot_and_account_leave_clears_it(self):
        self.logger.on_request(self.processor)
        self.box.stage = 2
        self.box.rotation[1] = self.box.rotation[0]
        self.logger.on_request(self.processor)
        self.assertEqual(2, self.logger.openRequests[self.processor]['lootboxStage'])
        self.logger.on_wt_account_left(None)
        self.assertEqual(0, len(self.logger.openRequests))

    def test_empty_response_releases_request(self):
        self.logger.on_request(self.processor)
        self.logger.on_response(self.processor, 0, None)
        self.assertEqual(0, len(self.logger.openRequests))
        self.assertEqual([], self.events)

    def test_no_guarantee_is_explicitly_not_applicable(self):
        self.box.frequency, self.box.limitName = 0, None
        self.assertEqual('not_applicable', context_module.capture_context(self.box, self.tokens, 1)['guaranteeState'])

    def test_client_without_context_api_stays_unknown(self):
        context = context_module.capture_context(Box(), self.tokens, 1)
        self.assertIsNone(context['lootboxStage'])
        self.assertEqual('unknown', context['guaranteeState'])

    def test_incomplete_guarantee_pool_cannot_classify_independent_rewards(self):
        self.box.rotation[0][0]['limitIDsMap']['main_reward'] = [Bonus('unknown_bonus', {})]
        context = context_module.capture_context(self.box, self.tokens, 1)
        self.assertEqual('unknown', context['contextStatus'])
        self.assertIsNone(context['lootboxStage'])
        self.assertEqual([], context['guaranteeVehicleTags'])
        self.assertEqual([], context['guaranteeLootboxTags'])

    def test_missing_guarantee_api_cannot_classify_independent_rewards(self):
        self.box.getGuaranteedFrequency = None
        context = context_module.capture_context(self.box, self.tokens, 1)
        self.assertEqual('unknown', context['contextStatus'])
        self.assertIsNone(context['lootboxStage'])

    def test_invalid_stage_cannot_fall_back_to_common_slots(self):
        for stage in (0, 4, True, None):
            self.box.stage = stage
            context = context_module.capture_context(self.box, self.tokens, 1)
            self.assertEqual('unknown', context['contextStatus'])
            self.assertIsNone(context['lootboxStage'])

    def test_new_year_selector_is_scoped_to_known_unkeyed_ru_containers(self):
        self.assertEqual('reward', logger_module.token_count_mode(self.box, 0))
        self.assertEqual('net', logger_module.token_count_mode(self.box, 1))
        self.assertEqual('net', logger_module.token_count_mode(Box(tag='wt_hunter'), 0))
        self.assertEqual('net', logger_module.token_count_mode(Box(tag='ny_2027_surprise'), 0))
        self.assertEqual('net', logger_module.token_count_mode(Box(tag='ny_2027_tanks'), 0))
        self.assertEqual('net', logger_module.token_count_mode(Box(tag='ny_2027_small'), 0))
        original = logger_module.gamePublisher
        try:
            logger_module.gamePublisher = lambda: 'WARGAMING'
            self.assertEqual('net', logger_module.token_count_mode(self.box, 0))
        finally:
            logger_module.gamePublisher = original

    def test_new_year_response_uses_reward_quantity(self):
        self.logger.on_request(self.processor)
        self.logger.on_response(self.processor, 0, {'bonus': [{'tokens': {'lootBox:400091': {'count': 8}}}]})
        self.assertEqual([('ny_2027_big', 8)], self.events[0].parsed['lootboxesTokens'])
        self.assertEqual('reward', self.events[0].tokenCountMode)


class TokenCountsTest(unittest.TestCase):
    def setUp(self):
        self.logger = logger_module.OnLootboxLogger()
        self.logger.itemsCache = Object(items=Object(tokens=Tokens()))
        self.logger.goodiesCache = Object()

    def parse(self, tokens, mode='net', record_count=1, key=0):
        parsed = {}
        self.logger.parseTokens(parsed, {'tokens': tokens}, 400091, key, record_count, mode)
        return parsed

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

    def test_used_key_delta_is_restored_only_for_net_mode(self):
        tokens = {'lb_key:7': {'count': 0}, 'lb_key:8': {'count': 2}}
        self.assertEqual([('key_7', 1), ('key_8', 2)], sorted(self.parse(tokens, key=7)['lootboxesTokens']))
        self.assertEqual([('key_8', 2)], self.parse(tokens, 'reward', key=7)['lootboxesTokens'])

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

    def test_event_preserves_raw_bonus_and_records_count_semantics(self):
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
        self.assertEqual('reward', event.tokenCountMode)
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
        self.assertEqual('net', events[0].tokenCountMode)
        self.assertEqual([], events[0].parsed['lootboxesTokens'])
        self.assertEqual(5, events[0].recordBoxCount)
        self.assertEqual(2, events[0].rerollCount)
        self.assertFalse(events[0].claimed)


if __name__ == '__main__':
    unittest.main()
