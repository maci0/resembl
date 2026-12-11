; ---- 1000A2E0 ----
?_1064:
    push esi
    mov esi, dword [esp+8H]
    push edi
    push 2
    mov eax, dword [esi+14H]
    push eax
    call near [imp_WS2_32_Ordinal_22]
    mov ecx, dword [esi+14H]
    push ecx
    call near [imp_WS2_32_Ordinal_3]
    mov ecx, 21
    xor eax, eax
    lea edi, [esi+26420CH]
    mov dword [esi], 0
    mov dword [esi+14H], -1
    mov dword [esi+4H], 0
    rep stosd
    stosw
    push 1
    push ?_5224
    push 1280
    push ?_5209
    stosb
    call ?_0267
    add esp, 16
    xor eax, eax
    pop edi
    pop esi
    ret
