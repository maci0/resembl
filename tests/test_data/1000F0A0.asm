; ---- 1000F0A0 ----
?_1707:
    mov eax, dword [?_5381]
    push esi
    mov esi, dword [esp+8H]
    mov dword [esi+10H], eax
    call near [imp_timeGetTime]
    mov dword [esi+14H], eax
    mov eax, dword [?_5381]
    inc eax
    pop esi
    mov dword [?_5381], eax
    xor eax, eax
    ret
    nop
    nop
    nop
    nop
    nop
    nop
    nop
    nop
    nop
    nop
    nop
