'use strict';

const assert = require('assert');
const mod = require('../x.js');

function reset() {
  mod.state.liked.clear();
  mod.state.subs.clear();
  mod.state.v2c.clear();
  mod.state.errors.length = 0;
  mod.state.loggedIn = true;
  mod.state.ready = true;
  mod.state.booting = false;
  mod.state.likedHead = null;
  mod.state.likedComplete = false;
  for (const stateName of [
    'playlist', 'savedPlaylists', 'savedPlaylistContinuations',
    'savedLibraryContinuations', 'likedContinuations', 'pendingSavedPlaylists',
    'playlistMembers', 'playlistTokenOwners', 'completePlaylists', 'playlistFingerprints', 'shuffleControls',
    'music', 'purchased', 'accountVideos',
  ]) {
    const memberships = mod.state[stateName];
    if (memberships && typeof memberships.clear === 'function') memberships.clear();
  }
}

const playlistPage = {
  contents: [
    { playlistVideoRenderer: { videoId: 'playlist-custom-1' } },
    { playlistVideoRenderer: { videoId: 'playlist-system-1' } },
  ],
};

const capturedPlaylistAggregationPage = {
  contents: {
    tvBrowseRenderer: {
      content: {
        tvSurfaceContentRenderer: {
          content: {
            sectionListRenderer: {
              contents: [{
                shelfRenderer: {
                  content: {
                    horizontalListRenderer: {
                      items: [
                        {
                          tileRenderer: {
                            contentType: 'TILE_CONTENT_TYPE_PLAYLIST',
                            contentId: 'PLcaptured-owned',
                            onSelectCommand: {
                              browseEndpoint: { browseId: 'VLPLcaptured-owned' },
                            },
                          },
                        },
                        {
                          tileRenderer: {
                            contentType: 'TILE_CONTENT_TYPE_PLAYLIST',
                            contentId: 'FLcaptured-owned',
                            onSelectCommand: {
                              browseEndpoint: { browseId: 'VLFLcaptured-owned' },
                            },
                          },
                        },
                        {
                          tileRenderer: {
                            contentType: 'TILE_CONTENT_TYPE_PLAYLIST',
                            contentId: 'RDcaptured-owned',
                          },
                        },
                      ],
                    },
                  },
                },
              }],
            },
          },
        },
      },
    },
  },
};

const capturedPlaylistVideoListPage = {
  contents: {
    tvBrowseRenderer: {
      content: {
        tvSurfaceContentRenderer: {
          content: {
            twoColumnRenderer: {
              rightColumn: {
                playlistVideoListRenderer: {
                  playlistId: 'PLcaptured-owned',
                  contents: [{ tileRenderer: {
                    contentType: 'TILE_CONTENT_TYPE_VIDEO',
                    contentId: 'playlist-captured-tile-video',
                    onSelectCommand: { watchEndpoint: {
                      videoId: 'playlist-captured-tile-video',
                      playlistId: 'PLcaptured-owned',
                    } },
                  } }],
                  continuations: [{
                    nextContinuationData: { continuation: 'playlist-captured-next' },
                  }],
                },
              },
            },
          },
        },
      },
    },
  },
};

const musicLibraryPage = {
  contents: [
    { musicResponsiveListItemRenderer: { playlistItemData: { videoId: 'music-direct-1' } } },
    { musicResponsiveListItemRenderer: { playlistItemData: { videoId: 'music-direct-2' } } },
  ],
};

const artistLibraryPage = {
  musicShelfRenderer: {
    title: { runs: [{ text: 'Saved artist songs' }] },
    contents: [
      { musicResponsiveListItemRenderer: { playlistItemData: { videoId: 'music-artist-1' } } },
    ],
  },
};

const albumLibraryPage = {
  musicShelfRenderer: {
    title: { runs: [{ text: 'Saved album songs' }] },
    contents: [
      { musicResponsiveListItemRenderer: { playlistItemData: { videoId: 'music-album-1' } } },
    ],
  },
};

const publicYourLovePage = {
  musicShelfRenderer: {
    title: { runs: [{ text: 'Your Love' }] },
    contents: [{ musicResponsiveListItemRenderer: {
      playlistItemData: { videoId: 'music-public-your-love' },
    } }],
  },
};

const accountLibrarySource = {
  ownership: 'account',
  provenance: 'account-library',
  endpoint: 'FElibrary',
};

const accountCollectionSource = {
  ownership: 'account',
  provenance: 'account-collection',
  endpoint: 'FElibrary',
  collection: 'artist-album',
};

const purchasePage = {
  contents: [
    { videoRenderer: {
      videoId: 'purchased-1',
      badges: [{ metadataBadgeRenderer: { label: 'Purchased' } }],
    } },
    { videoRenderer: { videoId: 'not-purchased-1', badges: [] } },
  ],
};

const failedPlaylistSource = {
  status: 'failed',
  contents: [{ playlistVideoRenderer: { videoId: 'failed-source-video' } }],
};

const unknownPlaylistSource = {
  status: 'unknown',
  contents: [{ playlistVideoRenderer: { videoId: 'unknown-source-video' } }],
};

const accountLibraryResponses = {
  'FElibrary|FEplaylist_aggregation': {
    contents: [{ tileRenderer: {
      contentType: 'TILE_CONTENT_TYPE_PLAYLIST',
      contentId: 'PLowned-integration',
      onSelectCommand: { browseEndpoint: { browseId: 'VLPLowned-integration' } },
    } }],
  },
  'VLPLowned-integration|': {
    status: 'ok',
    contents: [{ playlistVideoRenderer: { videoId: 'playlist-integration-1' } }],
  },
  'FEmusic_library|FEmusic_last_played': {
    status: 'ok',
    musicShelfRenderer: { contents: [{ musicTwoRowItemRenderer: {
      navigationEndpoint: { browseEndpoint: { browseId: 'VLPLowned-music-collection' } },
    } }] },
  },
  'VLPLowned-music-collection|': {
    status: 'ok',
    contents: [{ musicResponsiveListItemRenderer: {
      playlistItemData: { videoId: 'music-integration-1' },
    } }],
  },
  'FEstorefront|ogUCKAQ%3D': {
    status: 'ok',
    contents: [{ videoRenderer: { videoId: 'storefront-unpurchased' } }],
  },
};

const reactiveSavedLibraryPage = {
  contents: [{ tileRenderer: {
    contentType: 'TILE_CONTENT_TYPE_PLAYLIST',
    contentId: 'PLreactive-owned',
    onSelectCommand: { browseEndpoint: { browseId: 'VLPLreactive-owned' } },
  } }],
  continuationItemRenderer: {
    continuationEndpoint: {
      continuationCommand: { token: 'reactive-library-next' },
    },
  },
};

const reactiveSavedLibraryContinuation = {
  contents: [{ tileRenderer: {
    contentType: 'TILE_CONTENT_TYPE_PLAYLIST',
    contentId: 'PLreactive-owned-2',
    onSelectCommand: { browseEndpoint: { browseId: 'VLPLreactive-owned-2' } },
  } }],
};

const reactiveSavedPlaylistPage = {
  contents: {
    playlistVideoListRenderer: {
      contents: [{ videoRenderer: { videoId: 'reactive-owned-video-1' } }],
      continuations: [{ nextContinuationData: { continuation: 'reactive-playlist-next' } }],
    },
  },
};

const reactiveSavedPlaylistContinuation = {
  contents: {
    playlistVideoListRenderer: {
      contents: [{ compactVideoRenderer: { videoId: 'reactive-owned-video-2' } }],
    },
  },
};

const reactivePublicPlaylistPage = {
  contents: {
    playlistVideoListRenderer: {
      contents: [{ videoRenderer: { videoId: 'reactive-public-video' } }],
    },
  },
};

const tests = {
  'orphan-accountvideos-not-authorized': () => {
    reset();
    mod.state.accountVideos.add('orphan-video');
    assert.strictEqual(mod.allowed('orphan-video'), false,
      'an ID present only in the non-authoritative accountVideos cache must stay blocked');
  },
  'account-library-source-requests': async () => {
    reset();
    const http = require('http');
    const requests = [];
    const server = http.createServer((request, response) => {
      let body = '';
      request.setEncoding('utf8');
      request.on('data', chunk => { body += chunk; });
      request.on('end', () => {
        const payload = JSON.parse(body);
        const key = payload.browseId + '|' + encodeURIComponent(payload.params || '');
        requests.push(key);
        response.writeHead(200, { 'content-type': 'application/json' });
        response.end(JSON.stringify(accountLibraryResponses[key]));
      });
    });
    await new Promise(resolve => server.listen(0, '127.0.0.1', resolve));
    const originalFetch = globalThis.fetch;
    globalThis.fetch = (input, init) => originalFetch(input, init);
    try {
      const port = server.address().port;
      await mod.accountLibraries({ apiBase: 'http://127.0.0.1:' + port });
      assert.deepStrictEqual(requests.sort(), [
        'FElibrary|FEplaylist_aggregation',
        'FEmusic_library|FEmusic_last_played',
        'FEstorefront|ogUCKAQ%3D',
        'VLPLowned-integration|',
        'VLPLowned-music-collection|',
      ], 'account library traversal must use proven source descriptors');
      assert.strictEqual(mod.allowed('playlist-integration-1'), true,
        'an owned aggregation playlist must authorize its videos');
      assert.strictEqual(mod.allowed('music-integration-1'), true,
        'an owned Music collection must authorize its videos through the forwarded descriptor');
      assert.strictEqual(mod.allowed('storefront-unpurchased'), false,
        'unmarked storefront content must remain blocked');
    } finally {
      globalThis.fetch = originalFetch;
      server.close();
    }
  },
  'live-liked-page-and-continuation': () => {
    reset();
    const url = new URL('https://www.youtube.com/youtubei/v1/browse');
    const page = (id, token) => ({
      contents: { playlistVideoListRenderer: {
        contents: [{ tileRenderer: {
          contentType: 'TILE_CONTENT_TYPE_VIDEO',
          contentId: id,
          onSelectCommand: { watchEndpoint: { videoId: id } },
        } }],
        continuations: token ? [{ nextContinuationData: { continuation: token } }] : [],
      } },
    });
    const filtered = mod.processApiPayload(url, page('new-phone-like', 'liked-page-2'), { browseId: 'VLLL' });
    assert.strictEqual(mod.allowed('new-phone-like'), true);
    assert.ok(JSON.stringify(filtered).includes('new-phone-like'));
    mod.processApiPayload(url, page('older-phone-like'), { continuation: 'liked-page-2' });
    assert.strictEqual(mod.allowed('older-phone-like'), true);
    mod.processApiPayload(url, page('unproven-like'), { continuation: 'unknown-token' });
    assert.strictEqual(mod.allowed('unproven-like'), false);
    mod.state.loggedIn = false;
    mod.processApiPayload(url, page('signed-out-like'), { browseId: 'VLLL' });
    assert.strictEqual(mod.state.liked.has('signed-out-like'), false);
  },
  'recent-account-library-refresh': async () => {
    reset();
    const state = mod.state;
    const previous = { fetch0: state.fetch0, ctx: state.ctx, librarySync: state.librarySync,
      librarySyncAfter: state.librarySyncAfter };
    state.ctx = {};
    state.librarySync = null;
    const requests = [];
    const responses = {
      VLLL: { contents: [{ playlistVideoRenderer: { videoId: 'fresh-phone-like' } }] },
      FElibrary: { contents: [{ tileRenderer: {
        contentType: 'TILE_CONTENT_TYPE_PLAYLIST', contentId: 'PLphone-saved',
      } }] },
      'VLPLphone-saved': { contents: [{ playlistVideoRenderer: { videoId: 'fresh-saved-only' } }] },
    };
    state.fetch0 = async (url, init) => {
      const id = JSON.parse(init.body).browseId;
      requests.push(id);
      assert.ok(responses[id], 'only the known library sources may be fetched');
      return { ok: true, json: async () => responses[id] };
    };
    try {
      const refresh = mod.refreshRecentAccountLibrary({});
      assert.strictEqual(mod.refreshRecentAccountLibrary({}), refresh, 'concurrent refresh calls must share one job');
      await refresh;
      assert.strictEqual(mod.allowed('fresh-phone-like'), true);
      assert.strictEqual(mod.allowed('fresh-saved-only'), true);
      assert.strictEqual(mod.allowed('unrelated-video'), false);
      assert.deepStrictEqual(requests.sort(), ['FElibrary', 'VLLL', 'VLPLphone-saved']);
      requests.length = 0;
      await mod.refreshRecentAccountLibrary({});
      assert.deepStrictEqual(requests.sort(), ['FElibrary', 'VLLL'],
        'a successfully loaded saved playlist must not be traversed on every refresh');
    } finally {
      Object.assign(state, previous);
    }
  },
  'account-refresh-discards-late-results': async () => {
    reset();
    const state = mod.state;
    const previous = { fetch0: state.fetch0, ctx: state.ctx, librarySync: state.librarySync,
      librarySyncAfter: state.librarySyncAfter, loggedIn: state.loggedIn };
    state.ctx = {};
    state.librarySync = null;
    let release;
    const delayed = new Promise(resolve => { release = resolve; });
    state.fetch0 = async (url, init) => {
      await delayed;
      const id = JSON.parse(init.body).browseId;
      const response = id === 'VLLL'
        ? { contents: [{ playlistVideoRenderer: { videoId: 'old-account-like' } }] }
        : { contents: [{ tileRenderer: { contentType: 'TILE_CONTENT_TYPE_PLAYLIST',
          contentId: 'PLold-account' } }] };
      return { ok: true, json: async () => response };
    };
    try {
      const refresh = mod.refreshRecentAccountLibrary({});
      state.ctx = {};
      state.loggedIn = false;
      release();
      await refresh;
      assert.strictEqual(state.liked.has('old-account-like'), false);
      assert.strictEqual(state.savedPlaylists.has('VLPLold-account'), false);
    } finally {
      Object.assign(state, previous);
    }
  },
  'real-tv-playlist-continuation': () => {
    reset();
    const page = { continuationContents: { playlistVideoListContinuation: {
      contents: [{ tileRenderer: { contentType: 'TILE_CONTENT_TYPE_VIDEO',
        contentId: 'abcdefghijk', onSelectCommand: { watchEndpoint: { videoId: 'abcdefghijk' } } } }],
      continuations: [{ nextContinuationData: { continuation: 'next-page' } }],
    } }, unrelated: { tileRenderer: { contentType: 'TILE_CONTENT_TYPE_VIDEO', contentId: 'lmnopqrstuv' } } };
    assert.deepStrictEqual([...mod.collectLikedVideoIds(page, new Set())], ['abcdefghijk']);
    assert.deepStrictEqual([...mod.collectPlaylistVideoIds(page, new Set())], ['abcdefghijk']);
    mod.learnAccountPlaylistResponse(page, { browseId: 'VLLL' });
    assert.ok(mod.allowed('abcdefghijk'));
    assert.strictEqual(mod.allowed('lmnopqrstuv'), false);
    assert.ok(mod.state.likedContinuations.has('next-page'));
    assert.deepStrictEqual([...mod.state.playlistMembers.get('VLLL')], ['abcdefghijk']);
  },
  'saved-playlist-update-and-removal': async () => {
    reset();
    const state=mod.state,previous={fetch0:state.fetch0,ctx:state.ctx,librarySync:state.librarySync,librarySyncAfter:state.librarySyncAfter};
    state.ctx={};state.librarySync=null;
    let revision=1;
    state.fetch0=async(url,init)=>{
      const id=JSON.parse(init.body).browseId;
      let result;
      if(id==='VLLL')result={contents:[]};
      else if(id==='FElibrary')result={contents:revision===3?[]:[{tileRenderer:{
        contentType:'TILE_CONTENT_TYPE_PLAYLIST',contentId:'PLchanged',
        metadata:{tileMetadataRenderer:{title:{simpleText:'Saved'},lines:[{simpleText:'version '+revision}]}}
      }}]};
      else if(id==='VLPLchanged')result={contents:[{playlistVideoRenderer:{videoId:revision===1?'old-member':'new-member'}}]};
      else throw Error('unexpected request');
      return {ok:true,json:async()=>result};
    };
    try{
      await mod.refreshRecentAccountLibrary({});
      assert.strictEqual(mod.allowed('old-member'),true);
      revision=2;await mod.refreshRecentAccountLibrary({});
      assert.strictEqual(mod.allowed('old-member'),false);
      assert.strictEqual(mod.allowed('new-member'),true);
      revision=3;await mod.refreshRecentAccountLibrary({});
      assert.strictEqual(mod.allowed('new-member'),false);
    }finally{Object.assign(state,previous)}
  },
  'native-shuffle-control-and-approved-order': () => {
    reset();
    const p=JSON.parse(JSON.stringify(capturedPlaylistVideoListPage));
    const columns=p.contents.tvBrowseRenderer.content.tvSurfaceContentRenderer.content.twoColumnRenderer;
    const tile=columns.rightColumn.playlistVideoListRenderer.contents[0].tileRenderer;
    tile.contentId='abcdefghijk';tile.onSelectCommand.watchEndpoint.videoId='abcdefghijk';
    columns.leftColumn={entityMetadataRenderer:{buttons:[{buttonRenderer:{text:{simpleText:'Repeat'}}}]}};
    assert.strictEqual(mod.addPlaylistShuffleControl(p,{browseId:'VLPLcaptured-owned'}),false);
    mod.state.liked.add('abcdefghijk');
    assert.strictEqual(mod.addPlaylistShuffleControl(p,{browseId:'VLPLdifferent'}),false);
    assert.strictEqual(mod.addPlaylistShuffleControl(p,{browseId:'VLPLcaptured-owned'}),true);
    const buttons=columns.leftColumn.entityMetadataRenderer.buttons;
    assert.strictEqual(buttons[1].buttonRenderer.text.simpleText,'Shuffle');
    assert.deepStrictEqual(buttons[1].buttonRenderer.navigationEndpoint,{signalAction:{customAction:{action:'TT_APPROVED_SHUFFLE'}}});
    assert.strictEqual(mod.addPlaylistShuffleControl(p,{browseId:'VLPLcaptured-owned'}),false);
    assert.deepStrictEqual(mod.shuffleOrder(['a','b','a','c'],()=>0),['b','c','a']);
  },
  'shuffle-native-dispatch-and-recheck': async () => {
    reset();
    const oldLocation=globalThis.location,oldRegistry=globalThis._yttv,oldContext=mod.state.ctx;
    const id='VLPLcaptured-owned',a='abcdefghijk',b='lmnopqrstuv',blocked='zzzzzzzzzzz';
    const calls=[];
    const resolver={resolveCommand(cmd){calls.push(cmd);return 'native';}};
    try {
      globalThis.location={href:'https://www.youtube.com/tv#/browse?c='+id,hash:'#/browse?c='+id};
      globalThis._yttv={one:{instance:resolver},alias:{instance:resolver}};
      mod.state.ctx={client:{clientName:'TVHTML5'}};
      mod.state.liked.add(a);mod.state.liked.add(b);
      mod.state.playlistMembers.set(id,new Set([a,b,blocked]));
      mod.state.completePlaylists.add(id);mod.state.shuffleControls.add(id);
      assert.strictEqual(mod.installShuffleResolver(),true);
      const wrapped=resolver.resolveCommand;
      assert.strictEqual(mod.installShuffleResolver(),true);
      assert.strictEqual(resolver.resolveCommand,wrapped);
      assert.strictEqual(resolver.resolveCommand({browseEndpoint:{browseId:'other'}}),'native');
      assert.strictEqual(resolver.resolveCommand({signalAction:{customAction:{action:'TT_APPROVED_SHUFFLE'}}}),true);
      await Promise.resolve();await Promise.resolve();
      assert.strictEqual(calls.length,2);
      const first=calls[1].watchEndpoint.videoId;
      assert.ok(first===a||first===b);
      assert.strictEqual(mod.state.shuffleQueue.current,first);
      assert.strictEqual(mod.state.shuffleQueue.ids.length,1);
      const remaining=mod.state.shuffleQueue.ids[0];
      mod.state.liked.delete(remaining);
      assert.strictEqual(mod.playNextShuffled(),false);
      assert.strictEqual(calls.length,2,'revoked queued video must not dispatch');
      globalThis.location.hash='#/watch?v='+first;
      assert.strictEqual(resolver.resolveCommand({signalAction:{customAction:{action:'TT_APPROVED_SHUFFLE'}}}),true);
      await Promise.resolve();
      assert.strictEqual(calls.length,2,'command outside the playlist must not play');
    } finally {
      globalThis.location=oldLocation;globalThis._yttv=oldRegistry;
      mod.state.ctx=oldContext;mod.state.shuffleQueue=null;mod.state.shuffleLoading=null;
    }
  },
  'shuffle-ready-on-later-page': () => {
    reset();
    const id='VLPLcaptured-owned', item='abcdefghijk';
    const p=JSON.parse(JSON.stringify(capturedPlaylistVideoListPage));
    const c=p.contents.tvBrowseRenderer.content.tvSurfaceContentRenderer.content.twoColumnRenderer;
    // First-page rows were filtered; the later page is known from a completed scan.
    c.rightColumn.playlistVideoListRenderer.contents=[];
    c.leftColumn={entityMetadataRenderer:{buttons:[]}};
    mod.state.playlistMembers.set(id,new Set([item]));
    mod.state.completePlaylists.add(id);
    assert.strictEqual(mod.addPlaylistShuffleControl(p,{browseId:id}),false,'cached IDs do not grant access');
    mod.state.liked.add(item);
    mod.state.completePlaylists.delete(id);
    assert.strictEqual(mod.addPlaylistShuffleControl(p,{browseId:id}),false,'do not trust a partial cached list alone');
    mod.state.completePlaylists.add(id);
    assert.strictEqual(mod.addPlaylistShuffleControl(p,{browseId:id}),true,'later approved members supply Shuffle');
    assert.strictEqual(mod.addPlaylistShuffleControl(p,{browseId:id}),false);
    assert.strictEqual(c.leftColumn.entityMetadataRenderer.buttons.length,1);
  },
  'shuffle-rebinds-after-tv-resume': async () => {
    reset();
    const oldContext=mod.state.ctx,oldRegistry=globalThis._yttv,oldLocation=globalThis.location;
    const id='VLPLcaptured-owned',target='abcdefghijk',command={signalAction:{customAction:{action:'TT_APPROVED_SHUFFLE'}}};
    const oldCalls=[],newCalls=[];
    const first={resolveCommand(c){oldCalls.push(c);return 'old native'}};
    const second={resolveCommand(c){newCalls.push(c);return 'new native'}};
    try {
      globalThis.location={href:'https://www.youtube.com/tv#/browse?c='+id,hash:'#/browse?c='+id};
      globalThis._yttv={one:{instance:first}};
      mod.state.ctx={client:{clientName:'TVHTML5'}};
      mod.state.liked.add(target);mod.state.playlistMembers.set(id,new Set([target]));
      mod.state.completePlaylists.add(id);mod.state.shuffleControls.add(id);
      assert.strictEqual(mod.installShuffleResolver(),true);
      // The shell survives but its command handler is replaced during resume.
      globalThis._yttv.one.instance=second;
      assert.strictEqual(mod.installShuffleResolver(),true);
      assert.strictEqual(second.resolveCommand(command),true,'the visible handler must own Shuffle');
      await Promise.resolve();await Promise.resolve();
      assert.deepStrictEqual(newCalls,[{watchEndpoint:{videoId:target,playlistId:id.slice(2)}}]);
      assert.strictEqual(first.resolveCommand(command),true,'a retired handler may not start a second playback');
      await Promise.resolve();await Promise.resolve();
      assert.strictEqual(newCalls.length,1);
      assert.strictEqual(first.resolveCommand({browseEndpoint:{}}),'old native','do not swallow other commands');
      assert.strictEqual(oldCalls.length,1);
      globalThis._yttv={other:{instance:first}};
      assert.strictEqual(mod.installShuffleResolver(),true);
      assert.strictEqual(first.resolveCommand(command),true);
      await Promise.resolve();await Promise.resolve();
      assert.deepStrictEqual(oldCalls[1],{watchEndpoint:{videoId:target,playlistId:id.slice(2)}});
      assert.strictEqual(newCalls.length,1);
      globalThis._yttv={};
      assert.strictEqual(mod.installShuffleResolver(),false);
      assert.strictEqual(first.resolveCommand(command),true);
      await Promise.resolve();await Promise.resolve();
      assert.strictEqual(oldCalls.length,2);
    } finally {
      globalThis._yttv=oldRegistry;globalThis.location=oldLocation;
      mod.state.ctx=oldContext;mod.state.shuffleQueue=null;mod.state.shuffleLoading=null;
    }
  },
  'playlist-membership': () => {
    reset();
    const memberships = mod.collectPlaylistVideoIds(playlistPage);
    assert.deepStrictEqual([...memberships].sort(), ['playlist-custom-1', 'playlist-system-1']);
    assert.strictEqual(mod.allowed('playlist-custom-1'), true,
      'a video in an account-owned custom playlist must be allowed');
    assert.strictEqual(mod.allowed('unrelated-playlist-video'), false,
      'a video absent from account-owned playlists must remain blocked');
    const playlistIds = mod.collectPlaylistIds(capturedPlaylistAggregationPage);
    assert.deepStrictEqual([...playlistIds].sort(), [
      'VLFLcaptured-owned',
      'VLPLcaptured-owned',
      'VLRDcaptured-owned',
    ], 'captured playlist aggregation tiles must yield VL browse IDs for PL, FL, and RD');
    const capturedMemberships = mod.collectPlaylistVideoIds(capturedPlaylistVideoListPage, new Set());
    assert.deepStrictEqual([...capturedMemberships], ['playlist-captured-tile-video'],
      'captured playlistVideoListRenderer tile entries must contribute video membership');
    assert.deepStrictEqual(mod.continuationTokens(capturedPlaylistVideoListPage), ['playlist-captured-next'],
      'captured playlist video lists must expose nextContinuationData tokens');
  },
  'saved-playlist-response-is-learned-before-filtering': () => {
    reset();
    const browseUrl = new URL('https://www.youtube.com/youtubei/v1/browse');

    mod.processApiPayload(
      browseUrl,
      JSON.parse(JSON.stringify(reactiveSavedLibraryPage)),
      { browseId: 'FElibrary', params: 'FEplaylist_aggregation' },
    );
    assert.strictEqual(mod.state.savedPlaylists.has('VLPLreactive-owned'), true,
      'the account playlist aggregation response must establish saved-playlist provenance');
    assert.strictEqual(mod.state.savedLibraryContinuations.has('reactive-library-next'), true,
      'the account playlist aggregation continuation must retain account-library provenance');

    mod.processApiPayload(
      browseUrl,
      JSON.parse(JSON.stringify(reactiveSavedLibraryContinuation)),
      { continuation: 'reactive-library-next' },
    );
    assert.strictEqual(mod.state.savedPlaylists.has('VLPLreactive-owned-2'), true,
      'saved playlists discovered on an account-library continuation must inherit provenance');

    const filteredSaved = mod.processApiPayload(
      browseUrl,
      JSON.parse(JSON.stringify(reactiveSavedPlaylistPage)),
      { browseId: 'VLPLreactive-owned' },
    );
    assert.strictEqual(mod.allowed('reactive-owned-video-1'), true,
      'a video learned from a proven saved playlist response must be authorized immediately');
    assert.ok(JSON.stringify(filteredSaved).includes('reactive-owned-video-1'),
      'the just-learned saved-playlist video must survive that same response filter pass');
    assert.strictEqual(mod.state.savedPlaylistContinuations.has('reactive-playlist-next'), true,
      'saved-playlist continuation tokens must retain saved-playlist provenance');

    const filteredContinuation = mod.processApiPayload(
      browseUrl,
      JSON.parse(JSON.stringify(reactiveSavedPlaylistContinuation)),
      { continuation: 'reactive-playlist-next' },
    );
    assert.strictEqual(mod.allowed('reactive-owned-video-2'), true,
      'modern video renderers on a proven saved-playlist continuation must be authorized');
    assert.ok(JSON.stringify(filteredContinuation).includes('reactive-owned-video-2'),
      'saved-playlist continuation videos must survive their first filter pass');

    const filteredPublic = mod.processApiPayload(
      browseUrl,
      JSON.parse(JSON.stringify(reactivePublicPlaylistPage)),
      { browseId: 'VLPLnot-saved-by-account' },
    );
    assert.strictEqual(mod.allowed('reactive-public-video'), false,
      'an arbitrary public playlist must not establish playlist ownership');
    assert.ok(!JSON.stringify(filteredPublic).includes('reactive-public-video'),
      'an arbitrary public-playlist video must remain filtered out');
  },
  'music-library-membership': () => {
    reset();
    assert.deepStrictEqual([...mod.collectMusicLibraryVideoIds(musicLibraryPage, new Set())], [],
      'music responses without an explicit account-library source must not authorize videos');
    const memberships = mod.collectMusicLibraryVideoIds(musicLibraryPage, mod.state.music, accountLibrarySource);
    assert.deepStrictEqual([...memberships].sort(), ['music-direct-1', 'music-direct-2']);
    assert.strictEqual(mod.allowed('music-direct-1'), true,
      'a video directly represented in the owned Music library must be allowed');
    assert.strictEqual(mod.allowed('music-recommendation-1'), false,
      'a generic Music recommendation must remain blocked');
  },
  'music-artist-album-expansion': () => {
    reset();
    const memberships = mod.collectMusicCollectionVideoIds(
      [artistLibraryPage, albumLibraryPage], mod.state.music, accountCollectionSource);
    assert.deepStrictEqual([...memberships].sort(), ['music-album-1', 'music-artist-1']);
    assert.strictEqual(mod.allowed('music-artist-1'), true,
      'a video in an owned artist collection must be allowed');
    assert.strictEqual(mod.allowed('music-album-1'), true,
      'a video in an owned album collection must be allowed');
    assert.strictEqual(mod.allowed('music-public-artist-video'), false,
      'a video from a public artist page must remain blocked');
    const publicMemberships = mod.collectMusicCollectionVideoIds(
      [publicYourLovePage], new Set());
    assert.deepStrictEqual([...publicMemberships], [],
      'a public artist track titled Your Love must not be mistaken for an owned collection');
    assert.strictEqual(mod.allowed('music-public-your-love'), false,
      'a public artist track must remain blocked without account-library provenance');
    const collectionCards = mod.collectMusicCollectionBrowseIds({
      musicShelfRenderer: {
        title: { runs: [{ text: 'Saved artists' }] },
        contents: [{ musicTwoRowItemRenderer: {
          navigationEndpoint: { browseEndpoint: { browseId: 'UCsaved-artist' } },
        } }],
      },
    }, new Set(), accountCollectionSource);
    assert.deepStrictEqual([...collectionCards], ['UCsaved-artist'],
      'owned Music artist and album cards must seed authenticated collection expansion');
  },
  'purchased-ownership': () => {
    reset();
    const memberships = mod.collectPurchasedVideoIds(purchasePage);
    assert.deepStrictEqual([...memberships], ['purchased-1']);
    assert.strictEqual(mod.allowed('purchased-1'), true,
      'an explicitly purchased video must be allowed');
    assert.strictEqual(mod.allowed('not-purchased-1'), false,
      'generic player or browse visibility must not establish purchase ownership');
    const searchPurchase = mod.collectPurchasedVideoIds({
      searchQuery: 'Purchased',
      contents: [{ videoRenderer: {
        videoId: 'search-purchased',
        badges: [{ metadataBadgeRenderer: { label: 'Purchased' } }],
      } }],
    }, new Set());
    assert.deepStrictEqual([...searchPurchase], [],
      'a Purchased search filter must never establish ownership');
    const previewPurchase = mod.collectPurchasedVideoIds({
      contents: [{ videoRenderer: {
        videoId: 'preview-purchased',
        badges: [{ metadataBadgeRenderer: { label: 'Purchased' } }],
        menuRenderer: { label: 'Preview' },
      } }],
    }, new Set());
    assert.deepStrictEqual([...previewPurchase], [],
      'a preview menu must never establish ownership');
  },
  'continuation-traversal': () => {
    const response = {
      contents: [
        { continuationItemRenderer: {
          continuationEndpoint: { continuationCommand: { token: 'command-token' } },
        } },
        { continuationItemRenderer: {
          continuationEndpoint: { nextContinuationData: { continuation: 'next-data-token' } },
        } },
      ],
    };
    assert.deepStrictEqual(mod.continuationTokens(response), ['command-token', 'next-data-token'],
      'account source traversal must follow both continuation response shapes');
  },
  'failed-unknown-source-fail-closed': () => {
    reset();
    const failedMemberships = mod.collectPlaylistVideoIds(failedPlaylistSource);
    const unknownMemberships = mod.collectPlaylistVideoIds(unknownPlaylistSource);
    assert.deepStrictEqual([...failedMemberships], [],
      'failed account source evidence must contribute no playlist memberships');
    assert.deepStrictEqual([...unknownMemberships], [],
      'unknown account source evidence must contribute no playlist memberships');
    assert.strictEqual(mod.allowed('failed-source-video'), false,
      'failed source data must not authorize playback');
    assert.strictEqual(mod.allowed('unknown-source-video'), false,
      'unknown source data must not authorize playback');
  },
};

const selectedName = process.argv[2];
const selectedTests = selectedName ? { [selectedName]: tests[selectedName] } : tests;
if (selectedName && !selectedTests[selectedName]) {
  throw new Error('unknown library allowlist test: ' + selectedName);
}

const failures = [];
void (async () => {
  for (const [name, test] of Object.entries(selectedTests)) {
    try {
      await test();
      console.log('PASS ' + name);
    } catch (error) {
      failures.push(name + ' -> ' + error.message);
      console.error('FAIL ' + name + ' -> ' + error.message);
    }
  }
  if (failures.length) {
    console.error('Library allowlist baseline failures:\n' + failures.join('\n'));
    process.exitCode = 1;
  } else {
    console.log('All TizenTube library allowlist tests passed.');
  }
})();
