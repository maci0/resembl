; ---- 10015E00 ----
?_2418:
    push esi
    push 6
    push 1
    call ?_2609
    xor esi, esi
    add esp, 8
    cmp eax, esi
    jz ?_2420
?_2419: push eax
    call ?_2627
    add esp, 4
    call ?_2587
    cmp eax, esi
    jnz ?_2419
?_2420: mov eax, dword [?_5668]
    cmp eax, esi
    jz ?_2421
    push eax
    call ?_0663
    add esp, 4
    mov dword [?_5668], esi
?_2421: mov eax, dword [?_5690]
    cmp eax, esi
    jz ?_2422
    push eax
    call ?_0663
    add esp, 4
    mov dword [?_5690], esi
?_2422: mov eax, dword [?_5693]
    cmp eax, esi
    jz ?_2423
    push eax
    call ?_0663
    add esp, 4
    mov dword [?_5693], esi
?_2423: mov eax, dword [?_5669]
    cmp eax, esi
    jz ?_2424
    push eax
    call ?_0663
    add esp, 4
    mov dword [?_5669], esi
?_2424: pop esi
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
