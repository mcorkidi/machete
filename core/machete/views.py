from datetime import timedelta

from django.contrib.admin.views.decorators import staff_member_required
from django.core.paginator import Paginator
from django.db.models import Count
from django.utils import timezone
from django.views.decorators.cache import never_cache
from django.shortcuts import render, redirect
from .models import Contact, ClickWhatsApp
from django.contrib import messages
from django.http import JsonResponse

# Create your views here.


def index(request):
    if request.method == 'POST' and 'email_submit' in request.POST:
        name = request.POST.get('name', '').strip()
        email = request.POST.get('email', '').strip()
        
        if email:  # Basic check to avoid blank email
            # Save the contact
            Contact.objects.create(name=name, email=email)
            messages.success(request, "Thank you for subscribing!")
            return redirect('index')  # Redirect to prevent form resubmission on page refresh
        else:
            messages.error(request, "Please enter a valid email.")
    return render(request, 'machete/index.html')


def shop(request):


    return render(request, 'machete/shop.html')

def lodging(request):

    return render(request, 'machete/lodging.html')

def lessons(request):
    
    return render(request, 'machete/lessons.html')

def ipInfo(addr=''):
    from urllib.request import urlopen
    from json import load
    if addr == '':
        url = 'https://ipinfo.io/json'
    else:
        url = 'https://ipinfo.io/' + addr + '/json'
    res = urlopen(url)
    #response from url(if res==None then check connection)
    data = load(res)
    #will load the json response into data
    for attr in data.keys():
        #will print the data line by line
        print(attr,' '*13+'\t->\t',data[attr])
    return data
def track_click_ajax(request, link_name):
    if request.method == "POST":
        print('true')
        x_forwarded_for = request.META.get('HTTP_X_FORWARDED_FOR')
        if x_forwarded_for:
            ip = x_forwarded_for.split(',')[0]
        else:
            ip = request.META.get('REMOTE_ADDR')
        ipCall = ipInfo(ip)
        try: 
            if ipCall['bogon'] ==True:
                country = 'NA'
            else: 
                country = ipCall['country']
        except: 
            country = ipCall['country']
        newClick = ClickWhatsApp(country=country, from_site=link_name)
        newClick.save()
        return JsonResponse({'status': 'ok'})
    return JsonResponse({'status': 'error'}, status=400)

def rentals(request):

    return render(request, 'machete/rentals.html')

def club(request):

    return render(request, 'machete/club.html')

def facilities(request):

    return render(request, 'machete/facilities.html')

def trips(request):

    return render(request, 'machete/trips.html')

def spot(request):

    return render(request, 'machete/spot.html')

def restaurant(request):

    return render(request, 'machete/restaurant.html')

def contact(request):

    return render(request, 'machete/contact.html')


STATS_PERIODS = (("week", "Last week (7 days)", 7),
                 ("month", "Last month (30 days)", 30),
                 ("year", "Last year (365 days)", 365))


def _click_chart(field, period, now):
    days = next(days for key, _, days in STATS_PERIODS if key == period)
    rows = ClickWhatsApp.objects.filter(
        created_at__gte=now - timedelta(days=days), created_at__lte=now,
    ).values(field).annotate(count=Count('id')).order_by('-count', field)
    colors = ('#b45309', '#0369a1', '#15803d', '#7e22ce', '#be123c',
              '#0f766e', '#4338ca', '#a16207', '#475569', '#c2410c')
    # Combine blank values under one readable label.
    counts = {}
    for row in rows:
        label = row[field].strip() or 'Unknown'
        counts[label] = counts.get(label, 0) + row['count']
    total = sum(counts.values())
    segments, stops, cumulative = [], [], 0
    for i, (label, count) in enumerate(sorted(counts.items(), key=lambda item: (-item[1], item[0]))):
        start = cumulative / total * 100
        cumulative += count
        end = cumulative / total * 100
        color = colors[i % len(colors)]
        stops.append(f'{color} {start:.6f}% {end:.6f}%')
        segments.append({'label': label, 'count': count, 'percent': count / total * 100, 'color': color})
    return {'total': total, 'segments': segments, 'gradient': ', '.join(stops)}


@never_cache
@staff_member_required
def stats(request):
    valid_periods = {key for key, _, _ in STATS_PERIODS}
    country_period = request.GET.get('country_period', 'month')
    source_period = request.GET.get('source_period', 'month')
    if country_period not in valid_periods:
        country_period = 'month'
    if source_period not in valid_periods:
        source_period = 'month'
    now = timezone.now()
    contacts = Paginator(Contact.objects.order_by('-created_at', '-pk'), 50).get_page(request.GET.get('page'))
    return render(request, 'machete/stats.html', {
        'country_chart': _click_chart('country', country_period, now),
        'source_chart': _click_chart('from_site', source_period, now),
        'country_period': country_period,
        'source_period': source_period,
        'periods': STATS_PERIODS,
        'contacts': contacts,
        'as_of': now,
    })
