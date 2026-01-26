import unittest
from unittest.mock import patch, MagicMock
import sys
import os

sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))
from main import app

class CloudAppTestCase(unittest.TestCase):

    def setUp(self):
        """Executed before EVERY test. Sets up a fake server."""
        app.config['TESTING'] = True
        app.config['WTF_CSRF_ENABLED'] = False  
        app.config['SECRET_KEY'] = 'test_secret_key'
        self.client = app.test_client()

    # TEST PUBLIC ROUTES 

    def test_home_redirects_to_login(self):
        """Test that the root URL (/) kicks you to /login."""
        response = self.client.get('/')
        self.assertEqual(response.status_code, 302)
        self.assertIn('/login', response.headers['Location'])

    def test_login_page_loads(self):
        """Test that the login page loads successfully."""
        response = self.client.get('/login')
        self.assertEqual(response.status_code, 200)
        self.assertIn(b'Login', response.data) 


    def test_dashboard_protected_redirect(self):
        """Test that accessing /dashboard without logging in fails."""
        # Ensure no session exists
        with self.client.session_transaction() as sess:
            sess.clear()
        
        response = self.client.get('/dashboard')
        self.assertEqual(response.status_code, 302)
        self.assertIn('/login', response.headers['Location'])

    def test_logout_clears_session(self):
        """Test that /logout actually removes the user from the session."""
        with self.client.session_transaction() as sess:
            sess['user_uid'] = 'test_user_123'

        response = self.client.get('/logout')

        self.assertEqual(response.status_code, 302) 
        
        with self.client.session_transaction() as sess:
            self.assertNotIn('user_uid', sess)

    # MOCKED DATABASE 
    
    @patch('main.get_db_connection')
    def test_dashboard_loads_with_mock_db(self, mock_db_conn):
        
        mock_cursor = MagicMock()
        mock_cursor.fetchone.side_effect = [
            (1,),  
        ]
        mock_cursor.fetchall.return_value = [
            (101, 'test_note.txt', MagicMock(), 50, 0.9) 
        ]
        
        mock_conn = MagicMock()
        mock_conn.cursor.return_value = mock_cursor
        mock_db_conn.return_value = mock_conn

        # Fake a Login Session
        with self.client.session_transaction() as sess:
            sess['user_uid'] = 'fake_firebase_uid'

        
        response = self.client.get('/dashboard')

        #Assertions
        self.assertEqual(response.status_code, 200)
        self.assertIn(b'test_note.txt', response.data) 
        self.assertIn(b'Positive', response.data)      

    # MOCKED API CALLS 

    @patch('main.requests.get')
    def test_system_status_online(self, mock_get):
        """Test the System Status route without calling the real Cloud Function."""
        # Mock the API response
        mock_response = MagicMock()
        mock_response.status_code = 200
        mock_response.json.return_value = {"status": "online", "service": "Test"}
        mock_get.return_value = mock_response

        response = self.client.get('/check_system')

        # Verify
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json['status'], 'online')

if __name__ == '__main__':
    unittest.main()