import { useCallback, useEffect, useState } from 'react';
import { Building, MapPin, Pencil, Plus, Search, X } from 'lucide-react';
import {
  Badge,
  Button,
  Card,
  CardBody,
  EmptyState,
  Input,
  LoadingState,
  Modal,
  PageHeader,
  Table,
} from '../components/ui';
import { destinationService } from '../services/destinationService';
import { hotelService } from '../services/hotelService';
import './DirectoryPage.css';

const EMPTY_DEST = { name: '', state: '', country: 'India', notes: '', is_active: true };
const EMPTY_HOTEL = {
  name: '',
  destination: '',
  destination_name: '',
  address: '',
  contact_number: '',
  email: '',
  website: '',
  available_room_types: '',
  notes: '',
  is_active: true,
};

export function DirectoryPage() {
  const [activeTab, setActiveTab] = useState('hotels');
  const [search, setSearch] = useState('');
  const [hotels, setHotels] = useState([]);
  const [destinations, setDestinations] = useState([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');

  const [destModalOpen, setDestModalOpen] = useState(false);
  const [editingDest, setEditingDest] = useState(null);
  const [destForm, setDestForm] = useState(EMPTY_DEST);

  const [hotelModalOpen, setHotelModalOpen] = useState(false);
  const [editingHotel, setEditingHotel] = useState(null);
  const [hotelForm, setHotelForm] = useState(EMPTY_HOTEL);

  const [saving, setSaving] = useState(false);
  const [modalError, setModalError] = useState('');

  const loadDirectory = useCallback(async () => {
    setLoading(true);
    setError('');
    try {
      const [hotelList, destList] = await Promise.all([
        hotelService.list({ search }),
        destinationService.list({ search }),
      ]);
      setHotels(Array.isArray(hotelList) ? hotelList : []);
      setDestinations(Array.isArray(destList) ? destList : []);
    } catch (err) {
      setError(err?.message || 'Unable to load shared directory.');
    } finally {
      setLoading(false);
    }
  }, [search]);

  useEffect(() => {
    const timer = setTimeout(loadDirectory, 180);
    return () => clearTimeout(timer);
  }, [loadDirectory]);

  function openDestModal(dest = null) {
    setModalError('');
    setEditingDest(dest);
    setDestForm(
      dest
        ? {
            name: dest.name || '',
            state: dest.state || '',
            country: dest.country || 'India',
            notes: dest.notes || '',
            is_active: dest.is_active ?? true,
          }
        : EMPTY_DEST
    );
    setDestModalOpen(true);
  }

  function openHotelModal(hotel = null) {
    setModalError('');
    setEditingHotel(hotel);
    setHotelForm(
      hotel
        ? {
            name: hotel.name || '',
            destination: hotel.destination ? String(hotel.destination) : '',
            destination_name: hotel.destination_name || '',
            address: hotel.address || '',
            contact_number: hotel.contact_number || '',
            email: hotel.email || '',
            website: hotel.website || '',
            available_room_types: hotel.available_room_types || '',
            notes: hotel.notes || '',
            is_active: hotel.is_active ?? true,
          }
        : EMPTY_HOTEL
    );
    setHotelModalOpen(true);
  }

  async function saveDestination(e) {
    e.preventDefault();
    setModalError('');
    if (!destForm.name.trim()) {
      setModalError('Destination name is required.');
      return;
    }
    setSaving(true);
    try {
      if (editingDest) {
        await destinationService.update(editingDest.id, destForm);
      } else {
        await destinationService.create(destForm);
      }
      setDestModalOpen(false);
      await loadDirectory();
    } catch (err) {
      setModalError(err?.message || 'Unable to save destination.');
    } finally {
      setSaving(false);
    }
  }

  async function saveHotel(e) {
    e.preventDefault();
    setModalError('');
    if (!hotelForm.name.trim()) {
      setModalError('Hotel name is required.');
      return;
    }
    const payload = {
      ...hotelForm,
      destination: hotelForm.destination ? Number(hotelForm.destination) : null,
    };
    setSaving(true);
    try {
      if (editingHotel) {
        await hotelService.update(editingHotel.id, payload);
      } else {
        await hotelService.create(payload);
      }
      setHotelModalOpen(false);
      await loadDirectory();
    } catch (err) {
      setModalError(err?.message || 'Unable to save hotel.');
    } finally {
      setSaving(false);
    }
  }

  const hotelColumns = [
    {
      key: 'name',
      header: 'Hotel Name',
      render: (row) => (
        <div>
          <div style={{ fontWeight: 500 }}>{row.name}</div>
          {row.address && (
            <div style={{ fontSize: 'var(--text-xs)', color: 'var(--text-secondary)' }}>
              {row.address}
            </div>
          )}
        </div>
      ),
    },
    {
      key: 'destination_name',
      header: 'Destination',
      render: (row) => row.destination_name || row.destination_label || '—',
    },
    {
      key: 'contact_number',
      header: 'Contact',
      render: (row) => row.contact_number || '—',
    },
    {
      key: 'available_room_types',
      header: 'Room Types',
      render: (row) => row.available_room_types || '—',
    },
    {
      key: 'is_active',
      header: 'Status',
      render: (row) => (
        <Badge variant={row.is_active ? 'success' : 'neutral'} dot>
          {row.is_active ? 'Active' : 'Inactive'}
        </Badge>
      ),
    },
    {
      key: 'actions',
      header: 'Actions',
      align: 'right',
      render: (row) => (
        <Button
          variant="ghost"
          size="icon-sm"
          onClick={() => openHotelModal(row)}
          aria-label={`Edit ${row.name}`}
        >
          <Pencil size={15} />
        </Button>
      ),
    },
  ];

  const destColumns = [
    {
      key: 'name',
      header: 'Destination',
      render: (row) => <span style={{ fontWeight: 500 }}>{row.name}</span>,
    },
    {
      key: 'state',
      header: 'State / Region',
      render: (row) => row.state || '—',
    },
    {
      key: 'country',
      header: 'Country',
      render: (row) => row.country || '—',
    },
    {
      key: 'is_active',
      header: 'Status',
      render: (row) => (
        <Badge variant={row.is_active ? 'success' : 'neutral'} dot>
          {row.is_active ? 'Active' : 'Inactive'}
        </Badge>
      ),
    },
    {
      key: 'actions',
      header: 'Actions',
      align: 'right',
      render: (row) => (
        <Button
          variant="ghost"
          size="icon-sm"
          onClick={() => openDestModal(row)}
          aria-label={`Edit ${row.name}`}
        >
          <Pencil size={15} />
        </Button>
      ),
    },
  ];

  return (
    <div className="tc-directory">
      <PageHeader
        title="Shared Directory"
        subtitle="Organization-wide hotels and destinations available to all staff."
        actions={
          <Button
            variant="primary"
            onClick={() => (activeTab === 'hotels' ? openHotelModal() : openDestModal())}
          >
            <Plus size={16} />
            <span>{activeTab === 'hotels' ? 'Add Hotel' : 'Add Destination'}</span>
          </Button>
        }
      />

      <div className="tc-directory__toolbar">
        <div className="tc-view-tabs" role="tablist">
          <button
            type="button"
            role="tab"
            aria-selected={activeTab === 'hotels'}
            className={`tc-view-tab ${activeTab === 'hotels' ? 'tc-view-tab--active' : ''}`}
            onClick={() => setActiveTab('hotels')}
          >
            Hotels ({hotels.length})
          </button>
          <button
            type="button"
            role="tab"
            aria-selected={activeTab === 'destinations'}
            className={`tc-view-tab ${activeTab === 'destinations' ? 'tc-view-tab--active' : ''}`}
            onClick={() => setActiveTab('destinations')}
          >
            Destinations ({destinations.length})
          </button>
        </div>

        <div className="tc-directory__search">
          <Input
            id="directory-search"
            icon={Search}
            placeholder={
              activeTab === 'hotels'
                ? 'Search hotels, destinations, contact...'
                : 'Search destinations, state, country...'
            }
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            trailing={
              search ? (
                <Button
                  variant="ghost"
                  size="icon-sm"
                  onClick={() => setSearch('')}
                  aria-label="Clear search"
                >
                  <X size={14} />
                </Button>
              ) : null
            }
          />
        </div>
      </div>

      <Card>
        <CardBody compact>
          {loading ? (
            <div style={{ padding: 'var(--space-4)' }}>
              <LoadingState rows={4} label="Loading directory..." />
            </div>
          ) : error ? (
            <EmptyState
              icon={MapPin}
              title="Could not load directory"
              description={error}
              action={
                <Button variant="secondary" size="sm" onClick={loadDirectory}>
                  Try again
                </Button>
              }
            />
          ) : activeTab === 'hotels' ? (
            <Table
              columns={hotelColumns}
              data={hotels}
              emptyState={
                <EmptyState
                  icon={Building}
                  title="No hotels in directory"
                  description="Add shared hotels here or save them directly while creating a booking."
                  action={
                    <Button variant="primary" size="sm" onClick={() => openHotelModal()}>
                      <Plus size={14} />
                      <span>Add Hotel</span>
                    </Button>
                  }
                />
              }
            />
          ) : (
            <Table
              columns={destColumns}
              data={destinations}
              emptyState={
                <EmptyState
                  icon={MapPin}
                  title="No destinations in directory"
                  description="Add reusable destinations for your agency's multi-stop itineraries."
                  action={
                    <Button variant="primary" size="sm" onClick={() => openDestModal()}>
                      <Plus size={14} />
                      <span>Add Destination</span>
                    </Button>
                  }
                />
              }
            />
          )}
        </CardBody>
      </Card>

      {/* Destination Modal */}
      <Modal
        open={destModalOpen}
        onClose={() => setDestModalOpen(false)}
        title={editingDest ? 'Edit Destination' : 'Add Destination'}
        footer={
          <>
            <Button variant="secondary" onClick={() => setDestModalOpen(false)} disabled={saving}>
              Cancel
            </Button>
            <Button variant="primary" onClick={saveDestination} disabled={saving}>
              {saving ? 'Saving...' : 'Save Destination'}
            </Button>
          </>
        }
      >
        <form className="tc-directory__form" onSubmit={saveDestination}>
          {modalError && <div className="tc-form-alert">{modalError}</div>}
          <Input
            id="dest-name"
            label="Destination Name *"
            value={destForm.name}
            onChange={(e) => setDestForm((p) => ({ ...p, name: e.target.value }))}
            placeholder="e.g. Manali"
          />
          <div className="tc-directory__row">
            <Input
              id="dest-state"
              label="State / Region"
              value={destForm.state}
              onChange={(e) => setDestForm((p) => ({ ...p, state: e.target.value }))}
              placeholder="e.g. Himachal Pradesh"
            />
            <Input
              id="dest-country"
              label="Country"
              value={destForm.country}
              onChange={(e) => setDestForm((p) => ({ ...p, country: e.target.value }))}
              placeholder="e.g. India"
            />
          </div>
          <div className="tc-field">
            <label className="tc-field__label" htmlFor="dest-notes">
              Notes
            </label>
            <textarea
              id="dest-notes"
              className="tc-textarea"
              value={destForm.notes}
              onChange={(e) => setDestForm((p) => ({ ...p, notes: e.target.value }))}
              placeholder="Best season, transfer tips..."
            />
          </div>
          <label className="tc-checkbox-row">
            <input
              type="checkbox"
              checked={destForm.is_active}
              onChange={(e) => setDestForm((p) => ({ ...p, is_active: e.target.checked }))}
            />
            <span>Active in directory</span>
          </label>
        </form>
      </Modal>

      {/* Hotel Modal */}
      <Modal
        open={hotelModalOpen}
        onClose={() => setHotelModalOpen(false)}
        title={editingHotel ? 'Edit Hotel' : 'Add Hotel'}
        footer={
          <>
            <Button variant="secondary" onClick={() => setHotelModalOpen(false)} disabled={saving}>
              Cancel
            </Button>
            <Button variant="primary" onClick={saveHotel} disabled={saving}>
              {saving ? 'Saving...' : 'Save Hotel'}
            </Button>
          </>
        }
      >
        <form className="tc-directory__form" onSubmit={saveHotel}>
          {modalError && <div className="tc-form-alert">{modalError}</div>}
          <Input
            id="hotel-name"
            label="Hotel Name *"
            value={hotelForm.name}
            onChange={(e) => setHotelForm((p) => ({ ...p, name: e.target.value }))}
            placeholder="e.g. Taj Fort Aguada Resort"
          />
          <div className="tc-directory__row">
            <div className="tc-select-field">
              <label className="tc-select-field__label" htmlFor="hotel-dest-select">
                Saved Destination
              </label>
              <select
                id="hotel-dest-select"
                className="tc-select"
                value={hotelForm.destination}
                onChange={(e) => {
                  const val = e.target.value;
                  const found = destinations.find((d) => String(d.id) === val);
                  setHotelForm((p) => ({
                    ...p,
                    destination: val,
                    destination_name: found ? found.name : p.destination_name,
                  }));
                }}
              >
                <option value="">Select destination (optional)</option>
                {destinations.map((d) => (
                  <option key={d.id} value={d.id}>
                    {d.name}
                  </option>
                ))}
              </select>
            </div>
            <Input
              id="hotel-dest-name"
              label="Destination Name"
              value={hotelForm.destination_name}
              onChange={(e) => setHotelForm((p) => ({ ...p, destination_name: e.target.value }))}
              placeholder="e.g. Goa"
            />
          </div>
          <Input
            id="hotel-address"
            label="Address"
            value={hotelForm.address}
            onChange={(e) => setHotelForm((p) => ({ ...p, address: e.target.value }))}
            placeholder="Street, city, landmark"
          />
          <div className="tc-directory__row">
            <Input
              id="hotel-contact"
              label="Contact Number"
              value={hotelForm.contact_number}
              onChange={(e) => setHotelForm((p) => ({ ...p, contact_number: e.target.value }))}
              placeholder="+91 ..."
            />
            <Input
              id="hotel-email"
              label="Email"
              type="email"
              value={hotelForm.email}
              onChange={(e) => setHotelForm((p) => ({ ...p, email: e.target.value }))}
              placeholder="reservations@hotel.com"
            />
          </div>
          <Input
            id="hotel-rooms"
            label="Available Room Types"
            value={hotelForm.available_room_types}
            onChange={(e) =>
              setHotelForm((p) => ({ ...p, available_room_types: e.target.value }))
            }
            placeholder="Deluxe, Suite, Cottage"
          />
          <Input
            id="hotel-website"
            label="Website"
            value={hotelForm.website}
            onChange={(e) => setHotelForm((p) => ({ ...p, website: e.target.value }))}
            placeholder="https://..."
          />
          <label className="tc-checkbox-row">
            <input
              type="checkbox"
              checked={hotelForm.is_active}
              onChange={(e) => setHotelForm((p) => ({ ...p, is_active: e.target.checked }))}
            />
            <span>Active in directory</span>
          </label>
        </form>
      </Modal>
    </div>
  );
}
