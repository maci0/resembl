; ---- 100140A9 ----
?_2193:
    push ebp
    push esi
    push edi
    push 10
    push 5
    push 1
    call ?_2609
    mov dword [?_5533], eax
    mov eax, dword [?_5338]
    add esp, 12
    cmp eax, 65559
    jl ?_2195
    mov esi, ?_5550
?_2194: mov ecx, dword [esi]
    push ecx
    call ?_2817
    mov dword [esi], eax
    add esi, 4
    add esp, 4
    cmp esi, ?_5551
    jl ?_2194
?_2195: mov esi, ?_5649
    mov edi, 65535
?_2196: cmp word [esi-170H], di
    jz ?_2200
    mov ecx, dword [esi-4H]
    lea eax, [esi-4H]
    cmp ecx, -1
    jnz ?_2197
    mov dword [eax], 0
    jmp ?_2198
?_2197: push ecx
    push 0
    push 0
    push eax
    call ?_2425
    add esp, 16
?_2198: mov eax, dword [esi]
    cmp eax, -1
    jnz ?_2199
    mov dword [esi], 0
    jmp ?_2200
?_2199: push eax
    push 0
    push 0
    push esi
    call ?_2425
    add esp, 16
?_2200: add esi, 540
    cmp esi, ?_5661
    jl ?_2196
    mov eax, dword [?_5539]
    xor ebp, ebp
    test eax, eax
    jle ?_2214
    xor edi, edi
?_2201: mov edx, dword [?_5669]
    xor eax, eax
    mov ax, word [edi+edx]
    lea esi, [edi+edx]
    mov edx, dword [?_5693]
    mov ecx, eax
    shl ecx, 6
    add edx, ecx
    cmp byte [eax+edx], 29
    jnz ?_2202
    mov dword [esi+24H], 0
?_2202: mov eax, dword [esi+6H]
    cmp eax, -1
    je ?_2213
    push eax
    lea eax, [esp+18H]
    lea ecx, [esp+14H]
    push eax
    lea edx, [esp+14H]
    push ecx
    push edx
    call ?_2425
    add esp, 16
    test eax, eax
    jnz ?_2203
    push 1
    push ?_5345
    push 4176
    push ?_5346
    call ?_0267
    add esp, 16
    jmp ?_2213
?_2203: mov eax, dword [esp+0CH]
    test eax, eax
    jz ?_2206
    mov ecx, dword [eax+5DH]
    test ecx, ecx
    jnz ?_2204
    mov dword [eax+5DH], esi
    jmp ?_2213
?_2204: mov eax, dword [ecx+3FH]
    test eax, eax
    jz ?_2212
?_2205: mov ecx, eax
    mov eax, dword [ecx+3FH]
    test eax, eax
    jnz ?_2205
    jmp ?_2212
?_2206: mov eax, dword [esp+10H]
    test eax, eax
    jz ?_2209
    mov ecx, dword [eax+14H]
    test ecx, ecx
    jnz ?_2207
    mov dword [eax+14H], esi
    jmp ?_2213
?_2207: mov eax, dword [ecx+3FH]
    test eax, eax
    jz ?_2212
?_2208: mov ecx, eax
    mov eax, dword [ecx+3FH]
    test eax, eax
    jnz ?_2208
    jmp ?_2212
?_2209: mov eax, dword [esp+14H]
    mov ecx, dword [eax+178H]
    test ecx, ecx
    jnz ?_2210
    mov dword [eax+178H], esi
    jmp ?_2213
?_2210: mov eax, dword [ecx+3FH]
    test eax, eax
    jz ?_2212
?_2211: mov ecx, eax
    mov eax, dword [ecx+3FH]
    test eax, eax
    jnz ?_2211
?_2212: mov dword [ecx+3FH], esi
?_2213: mov eax, dword [?_5539]
    inc ebp
    add edi, 67
    cmp ebp, eax
    jl ?_2201
?_2214: call ?_3016
    pop edi
    pop esi
    mov eax, 1
    pop ebp
    add esp, 12
    ret
    nop
    nop
    nop
    nop
    nop
