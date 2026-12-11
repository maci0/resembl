; ---- 10015FE9 ----
?_2441:
    mov ecx, dword [esp+30H]
    xor edx, edx
    mov eax, ecx
    mov dl, byte [?_5532]
    shl eax, 4
    add eax, ecx
    lea eax, [eax+eax*4]
    lea esi, [ecx+eax*8]
    shl esi, 4
    add esi, ?_5667
    cmp ecx, edx
    mov dword [esp+8H], esi
    jne ?_2457
    lea eax, [esi+4H]
    mov ecx, 85
?_2442: mov dword [eax], 0
    add eax, 128
    dec ecx
    jnz ?_2442
    push ebx
    push edi
    push 6
    push 1
    call ?_2609
    add esp, 8
    test eax, eax
    je ?_2450
    push ebp
?_2443: xor edx, edx
    mov edi, dword [?_5668]
    mov dl, byte [eax]
    add edi, edx
    lea ecx, [edx+edx*2]
    shl ecx, 4
    add ecx, edx
    lea ecx, [ecx+ecx*2]
    cmp byte [edi+ecx*4], 10
    je ?_2449
    mov edx, dword [eax+5DH]
    push 255
    push 0
    push 1
    push edx
    call ?_2482
    mov ebx, eax
    add esp, 16
    test ebx, ebx
    mov dword [esp+10H], ebx
    mov dword [esp+3CH], 0
    je ?_2449
    mov edi, esi
?_2444: cmp dword [esp+3CH], 85
    jge ?_2449
    mov ax, word [edi]
    test ax, ax
    jz ?_2448
    and eax, 0FFFFH
    push eax
    mov eax, dword [ebx+14H]
    push 0
    push 1
    push eax
    call ?_2482
    add esp, 16
    test eax, eax
    jz ?_2448
    xor eax, eax
    mov dword [edi+4H], 1
    mov ax, word [edi]
    mov edx, dword [?_5693]
    mov ecx, eax
    mov ebx, 85
    shl ecx, 6
    add edx, ecx
    add eax, edx
    mov edx, esi
?_2445: lea ecx, [eax+2EH]
    mov esi, 4
?_2446: mov bp, word [edx]
    cmp bp, word [ecx]
    jnz ?_2447
    mov dword [edx+4H], 1
?_2447: add ecx, 2
    dec esi
    jnz ?_2446
    add edx, 128
    dec ebx
    jnz ?_2445
    mov ebx, dword [esp+10H]
    mov esi, dword [esp+14H]
?_2448: mov ecx, dword [esp+3CH]
    inc ecx
    add edi, 128
    mov dword [esp+3CH], ecx
    jmp ?_2444
?_2449: call ?_2587
    test eax, eax
    jne ?_2443
    pop ebp
?_2450: mov ebx, 85
?_2451: mov ecx, dword [?_5533]
    xor eax, eax
    mov ax, word [esi+3CH]
    mov edx, dword [ecx+5DH]
    push eax
    push 0
    push 1
    push edx
    call ?_2482
    add esp, 16
    test eax, eax
    jz ?_2452
    mov eax, dword [eax+14H]
    push 255
    push 0
    push 1
    push eax
    call ?_2482
    mov edi, eax
    mov eax, dword [esi+4H]
    add esp, 16
    test eax, eax
    jz ?_2452
    mov edx, dword [edi+14H]
    xor ecx, ecx
    mov cx, word [esi]
    push ecx
    push 0
    push 1
    push edx
    call ?_2482
    add esp, 16
    test eax, eax
    jnz ?_2452
    mov ax, word [esi]
    mov ecx, dword [edi+2H]
    push 1
    push eax
    push ecx
    call ?_2524
    add esp, 12
?_2452: add esi, 128
    dec ebx
    jnz ?_2451
    mov eax, 146
    lea edi, [esp+14H]
?_2453: mov edx, dword [?_5533]
    xor ebx, ebx
    push eax
    push ebx
    mov eax, dword [edx+5DH]
    push 1
    push eax
    call ?_2482
    mov esi, eax
    add esp, 16
    test esi, esi
    jz ?_2456
    mov ecx, dword [esi+14H]
    push 255
    push ebx
    push 1
    push ecx
    call ?_2482
    add esp, 16
    test eax, eax
    jz ?_2456
    mov edx, dword [eax+14H]
    push 5
    push 1
    push edx
    call ?_2482
    add esp, 12
    test eax, eax
    jz ?_2455
?_2454: inc ebx
    call ?_2461
    test eax, eax
    jnz ?_2454
?_2455: mov eax, dword [esi+14H]
    push 17
    push 4
    push 1
    push eax
    call ?_2482
    add esp, 16
    test eax, eax
    jz ?_2456
    xor ecx, ecx
    mov cl, byte [eax+1CH]
    cmp ecx, ebx
    jz ?_2456
    mov byte [eax+1CH], bl
?_2456: mov eax, dword [edi+4H]
    add edi, 4
    test eax, eax
    jnz ?_2453
    pop edi
    pop ebx
?_2457: pop esi
    add esp, 40
    ret
    nop
    nop
    nop
    nop
    nop
    nop
