; ---- 1000BBAC ----
?_1256:
    xor ebx, ebx
    test ebp, ebp
    jbe ?_1258
    mov esi, ?_5701
?_1257: push edi
    push 1
    lea ecx, [esi-4H]
    push 1
    push ecx
    call ?_2085
    add esp, 16
    test eax, eax
    je ?_1259
    push edi
    push 1
    push 4
    push esi
    call ?_2085
    add esp, 16
    test eax, eax
    je ?_1260
    push edi
    push 1
    lea edx, [esi+4H]
    push 1
    push edx
    call ?_2085
    add esp, 16
    test eax, eax
    je ?_1261
    push edi
    push 1
    lea eax, [esi+8H]
    push 4
    push eax
    call ?_2085
    add esp, 16
    test eax, eax
    je ?_1262
    push edi
    push 1
    lea ecx, [esi+0CH]
    push 1
    push ecx
    call ?_2085
    add esp, 16
    test eax, eax
    je ?_1263
    push edi
    push 1
    lea edx, [esi+10H]
    push 4
    push edx
    call ?_2085
    add esp, 16
    test eax, eax
    je ?_1264
    inc ebx
    add esi, 24
    cmp ebx, ebp
    jc ?_1257
?_1258: pop edi
    pop esi
    pop ebp
    mov eax, 1
    pop ebx
    add esp, 260
    ret
?_1259: push 1
    push ?_5242
    push 3714
    push ?_5244
    call ?_0267
    add esp, 16
    xor eax, eax
    pop edi
    pop esi
    pop ebp
    pop ebx
    add esp, 260
    ret
?_1260: push 1
    push ?_5241
    push 3715
    push ?_5244
    call ?_0267
    add esp, 16
    xor eax, eax
    pop edi
    pop esi
    pop ebp
    pop ebx
    add esp, 260
    ret
?_1261: push 1
    push ?_5240
    push 3716
    push ?_5244
    call ?_0267
    add esp, 16
    xor eax, eax
    pop edi
    pop esi
    pop ebp
    pop ebx
    add esp, 260
    ret
?_1262: push 1
    push ?_5239
    push 3717
    push ?_5244
    call ?_0267
    add esp, 16
    xor eax, eax
    pop edi
    pop esi
    pop ebp
    pop ebx
    add esp, 260
    ret
?_1263: push 1
    push ?_5238
    push 3718
    push ?_5244
    call ?_0267
    add esp, 16
    xor eax, eax
    pop edi
    pop esi
    pop ebp
    pop ebx
    add esp, 260
    ret
