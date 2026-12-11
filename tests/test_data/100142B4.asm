; ---- 100142B4 ----
?_2216:
    push ?_5695
    push esi
    call ?_2086
    mov al, byte [?_5696]
    add esp, 8
    test al, 02H
    je ?_2232
    mov eax, dword [?_5695]
    cmp eax, 65626
    jg ?_2232
    cmp eax, 65555
    jl ?_2232
    push esi
    push 1
    push 4
    push ?_5380
    mov dword [?_5547], edi
    call ?_2085
    add esp, 16
    test eax, eax
    je ?_2230
    push esi
    push 1
    push 4
    push ?_5776
    call ?_2085
    add esp, 16
    test eax, eax
    je ?_2230
    push esi
    push 1
    push 14
    push ?_5628
    call ?_2085
    add esp, 16
    test eax, eax
    je ?_2230
    push esi
    push 1
    push 1
    push ?_5532
    call ?_2085
    add esp, 16
    test eax, eax
    je ?_2230
    push esi
    push 1
    push 4
    push ?_5547
    call ?_2085
    add esp, 16
    test eax, eax
    je ?_2230
    push esi
    push 1
    push 4
    push ?_5529
    call ?_2085
    add esp, 16
    test eax, eax
    je ?_2230
    push esi
    push 1
    push 4
    push ?_5530
    call ?_2085
    add esp, 16
    test eax, eax
    je ?_2230
    push esi
    push 1
    push 4
    push ?_5531
    call ?_2085
    add esp, 16
    test eax, eax
    je ?_2230
    push esi
    push 1
    push 4
    push ?_5534
    call ?_2085
    push esi
    push 1
    push 24
    push ?_5699
    call ?_2085
    mov eax, dword [?_5338]
    add esp, 32
    cmp eax, 65584
    jl ?_2217
    push esi
    push 1
    push 4
    push ?_5381
    call ?_2085
    add esp, 16
?_2217: cmp dword [?_5338], 65597
    jl ?_2218
    push esi
    push 1
    push 4
    push ?_5527
    call ?_2085
    add esp, 16
    jmp ?_2219
?_2218: mov dword [?_5527], 1000000
?_2219: push esi
    call ?_2117
    add esp, 4
    test eax, eax
    jnz ?_2220
    push 1
    push ?_5355
    push 4660
    jmp ?_2231
?_2220: push esi
    call ?_2122
    add esp, 4
    test eax, eax
    jnz ?_2221
    push 1
    push ?_5354
    push 4669
    jmp ?_2233
?_2221: push esi
    call ?_2143
    add esp, 4
    test eax, eax
    jnz ?_2222
    push 1
    push ?_5353
    push 4678
    jmp ?_2228
?_2222: push esi
    call ?_2153
    add esp, 4
    test eax, eax
    jnz ?_2223
    push 1
    push ?_5352
    push 4687
    jmp ?_2231
?_2223: mov eax, ?_5633
    mov ecx, 65535
?_2224: cmp word [eax-2H], cx
    jz ?_2225
    cmp byte [eax], 6
    jnz ?_2225
    mov byte [eax], 5
?_2225: add eax, 540
    cmp eax, ?_5657
    jl ?_2224
    push esi
    call ?_2177
    add esp, 4
    test eax, eax
    jnz ?_2226
    push 1
    push ?_5351
    push 4699
    jmp ?_2233
?_2226: mov eax, dword [?_5338]
    cmp eax, 65605
    jl ?_2227
    push eax
    push esi
    call ?_1253
    add esp, 8
    test eax, eax
    jnz ?_2227
    push 1
    push ?_5350
    push 4710
    push ?_5346
    call ?_0267
    push esi
    call ?_0905
    add esp, 20
    xor eax, eax
    pop edi
    pop esi
    ret
?_2227: call ?_2192
    test eax, eax
    jnz ?_2229
    push 1
    push ?_5349
    push 4719
?_2228: push ?_5346
    call ?_0267
    push esi
    call ?_0905
    mov edx, dword [?_5698]
    push edx
    call ?_0663
    add esp, 24
    mov dword [?_5698], edi
    xor eax, eax
    pop edi
    pop esi
    ret
?_2229: push esi
    call ?_0905
    add esp, 4
    mov eax, 1
    pop edi
    pop esi
    ret
?_2230: push 1
    push ?_5348
    push 4638
?_2231: push ?_5346
    call ?_0267
    push esi
    call ?_0905
    mov eax, dword [?_5698]
    push eax
    call ?_0663
    add esp, 24
    mov dword [?_5698], edi
    xor eax, eax
    pop edi
    pop esi
    ret
?_2232: push 1
    push ?_5348
    push 4618
?_2233: push ?_5346
    call ?_0267
    push esi
    call ?_0905
    mov ecx, dword [?_5698]
    push ecx
    call ?_0663
    add esp, 24
    mov dword [?_5698], edi
    xor eax, eax
    pop edi
    pop esi
    ret
    nop
    nop
    nop
    nop
?_2234: sub esp, 36
    push ebx
    mov ebx, dword [esp+2CH]
    mov eax, dword [ebx]
    test ah, 60H
    jz ?_2235
    push 1
    push ?_5359
    push 580
    push ?_5358
    call ?_0267
    mov eax, dword [esp+40H]
    push eax
    push ebx
    mov byte [eax], 2
    call ?_1110
    add esp, 24
    inc eax
    neg eax
    sbb eax, eax
    pop ebx
    neg eax
    dec eax
    add esp, 36
    ret
