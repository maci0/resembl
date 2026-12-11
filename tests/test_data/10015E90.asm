; ---- 10015E90 ----
?_2425:
    mov eax, dword [?_5693]
    push ebx
    push esi
    test eax, eax
    push edi
    je ?_2438
    mov edi, dword [esp+10H]
    test edi, edi
    jz ?_2426
    mov dword [edi], 0
?_2426: mov ebx, dword [esp+14H]
    test ebx, ebx
    jz ?_2427
    mov dword [ebx], 0
?_2427: mov edx, dword [esp+18H]
    mov esi, dword [esp+1CH]
    test edx, edx
    jz ?_2430
    mov dword [edx], 0
    mov eax, ?_5632
    xor ecx, ecx
?_2428:
    cmp word [eax], -1
    jz ?_2429
    cmp dword [eax+4H], esi
    jz ?_2433
?_2429: add eax, 540
    inc ecx
    cmp ecx, 768
    jl ?_2428
?_2430: test edi, edi
    jz ?_2435
    mov eax, dword [?_5690]
    xor ecx, ecx
?_2431: cmp byte [eax], 0
    jz ?_2432
    cmp dword [eax+1H], esi
    jz ?_2434
?_2432: inc ecx
    add eax, 169
    cmp ecx, 256
    jl ?_2431
    jmp ?_2435
?_2433: pop edi
    pop esi
    mov dword [edx], eax
    mov eax, 3
    pop ebx
    ret
?_2434: mov dword [edi], eax
    pop edi
    pop esi
    mov eax, 1
    pop ebx
    ret
?_2435: test ebx, ebx
    jz ?_2438
    mov edx, dword [?_5539]
    mov eax, dword [?_5669]
    xor ecx, ecx
    test edx, edx
    jle ?_2438
?_2436: cmp word [eax], 0
    jz ?_2437
    cmp dword [eax+2H], esi
    jz ?_2439
    inc ecx
?_2437: add eax, 67
    cmp ecx, edx
    jl ?_2436
?_2438: pop edi
    pop esi
    xor eax, eax
    pop ebx
    ret
