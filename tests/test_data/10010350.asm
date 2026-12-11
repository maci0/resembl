; ---- 10010350 ----
?_1873:
    mov eax, dword [?_5380]
    push esi
    mov esi, dword [esp+8H]
    mov dword [esi+14H], eax
    call ?_3297
    add esi, 16
    push eax
    mov dword [esi], eax
    call ?_3028
    push esi
    call ?_1270
    sub eax, 65535
    add esp, 8
    neg eax
    sbb eax, eax
    pop esi
    neg eax
    dec eax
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
    nop
