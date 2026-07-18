# core/app_actions.py
from core.auth_flow import launch_and_reach_register
from core.register_flow import fill_registration_form
from core.profile_flow import verify_and_complete_profile
# Boshqa fayllar xato bermasligi uchun kerakli funksiyalarni eksport qilamiz
from core.ui_utils import click_by_text, type_text, check_text_exists 

def run_nusuk_registration(device_id, full_name, email, password):
    if not launch_and_reach_register(device_id):
        return False
    return fill_registration_form(device_id, full_name, email, password)

def handle_post_registration(device_id, otp_code, nationality, passport, visa_number):
    return verify_and_complete_profile(device_id, otp_code, nationality, passport, visa_number)