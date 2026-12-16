"""First-call and request payload tests against the local fake of the OurGroceries site.

Nothing here talks to the real service. Run with:

    python -m unittest discover -s tests -p 'test_requests.py'
"""
import unittest

from aiohttp import web

from ourgroceries import OurGroceries
from test_session import FakeOurGroceries, point_client_at


class RecordingFake(FakeOurGroceries):
    """The fake site, remembering what the client sent and answering like a list."""

    def __init__(self):
        super().__init__()
        self.commands = []

    async def _command(self, request):
        self.commands.append(await request.json())
        response = await super()._command(request)
        if response.status == 401:
            return response
        return web.json_response({'list': {'items': [{'id': 'I1', 'value': 'milk'}]}})


class RequestTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.server = RecordingFake()
        await self.server.start()
        self.addAsyncCleanup(self.server.stop)
        point_client_at(self, self.server.base_url)
        self.og = OurGroceries('user', 'password', timeout=0.5)

    async def assert_first_call_sends(self, call, expected):
        """The first call on a new client logs in by itself and sends the real ids."""
        await call
        self.assertEqual(self.server.sign_ins, 1)
        self.assertEqual(self.server.commands, [expected])

    # the first call on a new client

    async def test_get_category_items_as_first_call(self):
        await self.assert_first_call_sends(self.og.get_category_items(), {
            'command': 'getList', 'teamId': 'TEAM', 'listId': 'CAT'})

    async def test_create_category_as_first_call(self):
        await self.assert_first_call_sends(self.og.create_category('dairy'), {
            'command': 'insertItem', 'teamId': 'TEAM', 'value': 'dairy', 'listId': 'CAT'})

    async def test_get_master_list_as_first_call(self):
        await self.assert_first_call_sends(self.og.get_master_list(), {
            'command': 'getList', 'teamId': 'TEAM', 'listId': 'MASTER'})

    async def test_add_item_to_master_list_as_first_call(self):
        await self.assert_first_call_sends(self.og.add_item_to_master_list('milk', 'C1'), {
            'command': 'insertItem', 'teamId': 'TEAM', 'listId': 'MASTER', 'value': 'milk', 'categoryId': 'C1'})

    async def test_get_category_list_as_first_call(self):
        await self.assert_first_call_sends(self.og.get_category_list(), {
            'command': 'getCategoryList', 'teamId': 'TEAM'})

    async def test_delete_list_as_first_call(self):
        await self.assert_first_call_sends(self.og.delete_list('L1'), {
            'command': 'deleteList', 'teamId': 'TEAM', 'listId': 'L1'})

    async def test_change_item_on_list_as_first_call(self):
        await self.assert_first_call_sends(self.og.change_item_on_list('L1', 'I1', 'C1', 'oat milk'), {
            'command': 'changeItemValue', 'teamId': 'TEAM', 'listId': 'L1', 'itemId': 'I1',
            'newValue': 'oat milk', 'categoryId': 'C1'})

    async def test_edit_items_as_first_call(self):
        edits = [{'editType': 'delete', 'itemId': 'I1'}]
        await self.assert_first_call_sends(self.og.edit_items('L1', edits), {
            'command': 'edit', 'teamId': 'TEAM', 'listId': 'L1', 'edits': edits})

    # the session key stays out of the log

    async def test_session_key_is_not_logged(self):
        with self.assertLogs('ourgroceries', level='DEBUG') as logs:
            await self.og.login()

        self.assertEqual(self.og._session_key, 'KEY1')
        messages = [record.getMessage() for record in logs.records]
        self.assertFalse([message for message in messages if 'KEY1' in message])
        self.assertTrue([message for message in messages if 'found' in message and 'cookie' in message])

    # what the basic calls send

    async def test_get_my_lists_sends_the_overview_command(self):
        await self.assert_first_call_sends(self.og.get_my_lists(), {
            'command': 'getOverview', 'teamId': 'TEAM'})

    async def test_get_list_items_sends_the_list_id_and_marks_items_not_crossed_off(self):
        result = await self.og.get_list_items('L1')

        self.assertEqual(self.server.commands, [{'command': 'getList', 'teamId': 'TEAM', 'listId': 'L1'}])
        self.assertEqual(result['list']['items'], [{'id': 'I1', 'value': 'milk', 'crossedOff': False}])

    async def test_add_item_to_list_sends_the_item(self):
        await self.og.add_item_to_list('L1', 'milk')

        self.assertEqual(self.server.commands, [{
            'command': 'insertItem', 'teamId': 'TEAM', 'listId': 'L1', 'value': 'milk',
            'categoryId': 'uncategorized', 'note': None}])

    async def test_toggle_item_crossed_off_sends_the_item_and_state(self):
        await self.og.toggle_item_crossed_off('L1', 'I1', cross_off=True)

        self.assertEqual(self.server.commands, [{
            'command': 'setItemCrossedOff', 'teamId': 'TEAM', 'listId': 'L1', 'itemId': 'I1', 'crossedOff': True}])

    async def test_remove_item_from_list_sends_the_item(self):
        await self.og.remove_item_from_list('L1', 'I1')

        self.assertEqual(self.server.commands, [{
            'command': 'deleteItem', 'teamId': 'TEAM', 'listId': 'L1', 'itemId': 'I1'}])


if __name__ == '__main__':
    unittest.main()
