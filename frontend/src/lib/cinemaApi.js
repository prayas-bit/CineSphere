const API_URL = (import.meta.env.VITE_API_URL || 'http://localhost:8000').replace(/\/$/, '');
const TOKEN_KEY = 'cinesphere_token';

const request = async (path, options = {}) => {
    const token = localStorage.getItem(TOKEN_KEY);
    const headers = { ...options.headers };
    if (!(options.body instanceof FormData) && !headers['Content-Type']) {
        headers['Content-Type'] = 'application/json';
    }
    if (token) {
        headers.Authorization = `Bearer ${token}`;
    }

    const res = await fetch(`${API_URL}${path}`, { ...options, headers });
    if (res.status === 204) return null;

    const data = await res.json().catch(() => ({}));
    if (!res.ok) throw new Error(data.detail || 'Request failed.');
    return data;
};

export const cinemaApi = {
    listAdminMovies() {
        return request('/admin/movies');
    },

    saveMovie(movie, id = null) {
        return request(id ? `/admin/movies/${id}` : '/admin/movies', {
            method: id ? 'PUT' : 'POST',
            body: JSON.stringify(movie),
        });
    },

    async uploadMoviePoster(file) {
        const form = new FormData();
        form.append('file', file);
        const data = await request('/admin/movies/poster', { method: 'POST', body: form });
        return `${API_URL}${data.poster_url}`;
    },

    deleteMovie(id) {
        return request(`/admin/movies/${id}`, { method: 'DELETE' });
    },

    listScreens() {
        return request('/admin/screens');
    },

    saveScreen(screen, id = null) {
        return request(id ? `/admin/screens/${id}` : '/admin/screens', {
            method: id ? 'PUT' : 'POST',
            body: JSON.stringify(screen),
        });
    },

    deleteScreen(id) {
        return request(`/admin/screens/${id}`, { method: 'DELETE' });
    },

    listShowtimes() {
        return request('/admin/showtimes');
    },

    async createShowtimes({ movieId, screenId, price, slots }) {
        const data = await request('/admin/showtimes/bulk', {
            method: 'POST',
            body: JSON.stringify({
                movie_id: movieId,
                screen_id: screenId,
                price,
                showtimes: slots,
            }),
        });
        return data.created_count;
    },

    deleteShowtime(id) {
        return request(`/admin/showtimes/${id}`, { method: 'DELETE' });
    },

    getShowtimeOccupancy(showtimeId) {
        return request(`/admin/showtimes/${showtimeId}/occupancy`);
    },

    getCatalogFilters() {
        return request('/catalog/filters');
    },

    listNowShowing(filters) {
        const params = new URLSearchParams();
        if (filters.search) params.set('search', filters.search);
        if (filters.genre) params.set('genre', filters.genre);
        if (filters.showDate) params.set('show_date', filters.showDate);
        if (filters.screenId) params.set('screen_id', filters.screenId);
        const qs = params.toString();
        return request(`/catalog${qs ? `?${qs}` : ''}`);
    },

    getMovie(movieId) {
        return request(`/catalog/${movieId}`);
    },

    getShowtime(showtimeId) {
        return request(`/bookings/showtime/${showtimeId}`);
    },

    holdSeat(showtimeId, row, col) {
        return request('/bookings/lock', {
            method: 'POST',
            body: JSON.stringify({ showtime_id: Number(showtimeId), row, col }),
        });
    },

    releaseSeat(showtimeId, row, col) {
        return request('/bookings/release', {
            method: 'POST',
            body: JSON.stringify({ showtime_id: Number(showtimeId), row, col }),
        });
    },

    createBooking(showtimeId, seats) {
        const seatCoords = seats.map(seat => seat.split('-').map(Number));
        return request('/bookings/book', {
            method: 'POST',
            body: JSON.stringify({ showtime_id: Number(showtimeId), seats: seatCoords }),
        });
    },

    getBookingByReference(reference) {
        return request(`/bookings/reference/${encodeURIComponent(reference)}`);
    },

    getDashboard() {
        return request('/admin/dashboard');
    },
};
