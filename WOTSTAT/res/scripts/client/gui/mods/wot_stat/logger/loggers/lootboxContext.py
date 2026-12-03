"""Request-time context for a single loot box opening.

Counters describe reaching the configured threshold, not whether the server
forced a reward. Missing counters and batches deliberately remain unknown.
"""
from constants import LOOTBOX_TOKEN_PREFIX
from items import vehicles as vehicles_core


def unknown_context(status='unknown'):
  return dict(openingContextVersion=1, contextStatus=status, lootboxStage=None,
              guaranteeState='unknown', guaranteeLimitName=None,
              guaranteeFrequency=None, guaranteeAttemptsBefore=None,
              guaranteeVehicleTags=[], guaranteeLootboxTags=[])


def _integer(value):
  return isinstance(value, (int, long)) and not isinstance(value, bool)


def _guarantee_tags(box, tokens, stage, limitName):
  slots = list(box.getBonusSlots().itervalues())
  if stage is not None:
    slots.extend(box.getLootLists()[stage - 1].itervalues())
  vehicles, lootboxes = set(), set()
  found = False
  for slot in slots:
    for bonus in slot.get('limitIDsMap', {}).get(limitName, []):
      found = True
      if bonus.getName() == 'vehicles':
        # Use the configured compact descriptors, including already owned
        # vehicles. GUI bonus getters can omit items they cannot resolve.
        values = bonus.getValue()
        if isinstance(values, dict):
          values = [values]
        if not isinstance(values, (tuple, list)) or not values:
          raise ValueError('Missing guarantee vehicles')
        for value in values:
          for compactDescr in value:
            vehicles.add(vehicles_core.getVehicleType(abs(compactDescr)).name)
      elif bonus.getName() in ('tokens', 'lootBoxToken'):
        for tokenID in bonus.getValue():
          if tokenID.startswith(LOOTBOX_TOKEN_PREFIX):
            rewardBox = tokens.getLootBoxByTokenID(tokenID)
            if rewardBox is None:
              raise ValueError('Missing guarantee loot box')
            lootboxes.add(rewardBox.getType())
          else:
            raise ValueError('Unsupported guarantee token')
      else:
        raise ValueError('Unsupported guarantee reward')
  if not found or not (vehicles or lootboxes):
    raise ValueError('Missing guarantee reward pool')
  return sorted(vehicles), sorted(lootboxes)


def capture_context(box, tokens, count):
  if count != 1:
    # Even an ordered reward list can cross a stage/threshold. Do not copy the
    # request's initial stage to every element or use the final cache state.
    return unknown_context('batch')

  context = unknown_context('single')
  try:
    if box.hasLootLists():
      stage = box.getCurrentRotationStage()
      if _integer(stage) and 1 <= stage <= len(box.getLootLists()):
        context['lootboxStage'] = stage
      else:
        return unknown_context()
  except (AttributeError, IndexError, KeyError, TypeError, ValueError):
    return unknown_context()

  try:
    frequency = box.getGuaranteedFrequency()
    limitName = box.getGuaranteedFrequencyName()
    if not _integer(frequency) or frequency < 0:
      return unknown_context()
    context['guaranteeFrequency'] = frequency
    if frequency == 0 and not limitName:
      context['guaranteeState'] = 'not_applicable'
      return context
    if not isinstance(limitName, basestring) or not limitName or frequency == 0:
      return unknown_context()
    context['guaranteeLimitName'] = limitName
    vehicleTags, lootboxTags = _guarantee_tags(box, tokens, context['lootboxStage'], limitName)
    context['guaranteeVehicleTags'] = vehicleTags
    context['guaranteeLootboxTags'] = lootboxTags
  except Exception:
    # Empty lists mean no reward in that group only after a complete read.
    # Never misclassify a primary reward as independent after a parse error.
    return unknown_context()

  try:
    # getAttemptsAfterGuaranteedRewards() returns zero when a history/limit is
    # absent. Preserve that distinction; zero must come from an actual record.
    history = tokens.getLootBoxesInfo().get('history', {}).get(box.getHistoryName())
    if not isinstance(history, (tuple, list)) or len(history) != 4:
      return context
    limits = history[1]
    if not isinstance(limits, dict) or limitName not in limits:
      return context
    limit = limits[limitName]
    if not isinstance(limit, (tuple, list)) or len(limit) < 2:
      return context
    attempts = limit[1]
    if not _integer(attempts) or attempts < 0:
      return context
    context['guaranteeAttemptsBefore'] = attempts
    context['guaranteeState'] = 'threshold' if attempts + 1 >= frequency else 'not_reached'
  except (AttributeError, IndexError, KeyError, TypeError, ValueError):
    pass
  return context


def context_for_rewards(context, openCount, rewardCount, recordBoxCount):
  if openCount != 1 or rewardCount != 1 or recordBoxCount != 1:
    return unknown_context('batch')
  return context if context is not None else unknown_context()
