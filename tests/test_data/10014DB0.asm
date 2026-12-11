; ---- 10014DB0 ----
?_2300:
    sub esp, 128
    xor eax, eax
    lea ecx, [esp]
    push esi
    mov esi, dword [esp+8CH]
    mov al, byte [esi+10H]
    push eax
    push ?_5367
    push ecx
    call ?_3039
    lea edx, [esp+10H]
    push 1
    push edx
    push 933
    push ?_5358
    call ?_0267
    mov eax, dword [esi+10H]
    add esp, 28
    cmp eax, 6
    ja ?_2308
    jmp near [?_2309+eax*4]
?_2301: mov eax, dword [esp+88H]
    push esi
    push eax
    call ?_2234
    add esp, 8
    pop esi
    add esp, 128
    ret
?_2302: mov ecx, dword [esp+88H]
    push esi
    push ecx
    call ?_2239
    add esp, 8
    pop esi
    add esp, 128
    ret
?_2303: mov edx, dword [esp+88H]
    push esi
    push edx
    call ?_2249
    add esp, 8
    pop esi
    add esp, 128
    ret
?_2304: mov eax, dword [esp+88H]
    push esi
    push eax
    call ?_2268
    add esp, 8
    pop esi
    add esp, 128
    ret
?_2305: mov ecx, dword [esp+88H]
    push esi
    push ecx
    call ?_2275
    add esp, 8
    pop esi
    add esp, 128
    ret
?_2306: mov edx, dword [esp+88H]
    push esi
    push edx
    call ?_2285
    add esp, 8
    pop esi
    add esp, 128
    ret
?_2307: mov eax, dword [esp+88H]
    push esi
    push eax
    call ?_2290
    add esp, 8
    pop esi
    add esp, 128
    ret
