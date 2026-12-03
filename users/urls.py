from django.urls import path
from django.contrib.auth import views as auth_views
from django.views.generic import RedirectView
from . import views

urlpatterns = [
    # Autenticación y registro de usuarios (ruta corregida /users/signup/ con redirección compatible desde /users/Sing_up/)
    path('login/', auth_views.LoginView.as_view(template_name='users/login.html'), name='login'),
    path('logout/', auth_views.LogoutView.as_view(), name='logout'),
    path('signup/', views.Sing_up, name='Sing_up'),
    path('Sing_up/', RedirectView.as_view(pattern_name='Sing_up', permanent=False)),
    
    # Rutas de Dashboard y Roles
    path('mi-perfil/', views.perfil, name='perfil'),
    # Rutas de Dashboard según el rol activo (Donante o Receptor)
    path('dashboard/', views.dashboard, name='dashboard'),
    path('dashboardDonante/', views.dashboardDonante, name='dashboardDonante'),
    path('dashboardReceptor/', views.dashboardReceptor, name='dashboardReceptor'),
    
    # Preferencias de accesibilidad y descarga de reportes (CSV / PDF)
    path('configuracion/', views.configuracion, name='configuracion'),
    path('exportar-informe/', views.exportar_informe, name='exportarInforme'),

    # Rutas para restablecer contraseña
    path('reset_password/',
        auth_views.PasswordResetView.as_view(template_name='users/reset_password.html'),
        name='reset_password'),
    path('reset_password/enviado/',
        auth_views.PasswordResetDoneView.as_view(template_name='users/reset_done.html'),
        name='password_reset_done'),
        
    path('reset/<uidb64>/<token>/', 
         auth_views.PasswordResetConfirmView.as_view(template_name='users/reset_confirm.html'), 
         name='password_reset_confirm'),

    path('reset/done/', 
         auth_views.PasswordResetCompleteView.as_view(template_name='users/reset_complete.html'), 
         name='password_reset_complete'),

    #Rutas para KPIs de Donante y Receptor
    path('kpis/donante/', views.dashboard_kpis_donante, name='dashboard_kpis_donante'),
    path('api/kpis/donante/', views.api_kpis_donante, name='api_kpis_donante'),
    path('kpis/receptor/', views.dashboard_kpis_receptor, name='dashboard_kpis_receptor'),
    path('api/kpis/receptor/', views.api_kpis_receptor, name='api_kpis_receptor'),
]
