; ---- 10006728 ----
?_0654:
    mov edi, dword [ebp-4H]
    mov ebx, dword [ebp-8H]
    xor eax, eax
    lea ecx, [edi+edi*2]
    and ecx, 03H
    sub ebx, ecx
    jle ?_0655
    rep stosb
    mov ecx, ebx
    and ebx, 03H
    shr ecx, 2
    rep stosd
?_0655: add ecx, ebx
    rep stosb
    mov edi, dword [?_5515]
    mov eax, dword [?_5517]
    cmp eax, edi
    jge ?_0661
    mov eax, dword [?_5522]
    xor ecx, ecx
    test edi, edi
    jle ?_0657
?_0656: mov ebx, dword [eax+8H]
    test ebx, ebx
    jz ?_0657
    add eax, 16
    inc ecx
    cmp ecx, edi
    jl ?_0656
?_0657: mov ecx, dword [ebp+0CH]
    mov dword [eax+8H], edx
    mov dword [eax+4H], ecx
    mov ecx, dword [ebp+8H]
    mov dword [eax+0CH], ecx
    mov dword [eax], esi
    mov eax, dword [?_5516]
    mov edi, dword [?_5518]
    add eax, ecx
    cmp eax, edi
    mov dword [?_5516], eax
    jle ?_0658
    mov dword [?_5518], eax
?_0658: mov edi, dword [esi+10H]
    add edi, ecx
    mov ecx, dword [esi+18H]
    mov eax, edi
    mov dword [esi+10H], edi
    cmp eax, ecx
    jle ?_0659
    mov dword [esi+18H], eax
?_0659: mov eax, dword [?_5517]
    mov ecx, dword [?_5519]
    inc eax
    cmp eax, ecx
    mov dword [?_5517], eax
    jle ?_0660
    mov dword [?_5519], eax
?_0660: mov edi, dword [esi+14H]
    mov ecx, dword [esi+1CH]
    inc edi
    mov eax, edi
    mov dword [esi+14H], edi
    cmp eax, ecx
    jle ?_0662
    mov ecx, edi
    pop edi
    mov dword [esi+1CH], ecx
    pop esi
    mov eax, edx
    pop ebx
    mov esp, ebp
    pop ebp
    ret
?_0661: push ?_5138
    push 240
    push ?_5141
    call ?_0258
    mov edx, dword [ebp-4H]
    add esp, 12
?_0662: pop edi
    pop esi
    mov eax, edx
    pop ebx
    mov esp, ebp
    pop ebp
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
    nop
    nop
?_0663: mov edx, dword [esp+4H]
    push esi
    test edx, edx
    push edi
    je ?_0667
    mov eax, dword [?_5520]
    mov ecx, dword [?_5515]
    mov esi, dword [?_5522]
    dec eax
    mov dword [?_5520], eax
    xor eax, eax
    test ecx, ecx
    jle ?_0665
?_0664: cmp dword [esi+8H], edx
    jz ?_0665
    add esi, 16
    inc eax
    cmp eax, ecx
    jl ?_0664
?_0665: cmp eax, ecx
    jnz ?_0666
    push 1
    push ?_5144
    push 329
    push ?_5141
    call ?_0267
    add esp, 16
    pop edi
    pop esi
    ret
?_0666: mov edi, dword [esi+0CH]
    push edx
    mov dword [esi+8H], 0
    call ?_3158
    mov edx, dword [?_5517]
    add esp, 4
    dec edx
    mov dword [?_5517], edx
    mov eax, dword [esi]
    mov ecx, dword [eax+14H]
    dec ecx
    mov dword [eax+14H], ecx
    mov edx, dword [?_5516]
    sub edx, edi
    mov dword [?_5516], edx
    mov esi, dword [esi]
    mov ecx, dword [esi+10H]
    sub ecx, edi
    mov dword [esi+10H], ecx
    mov eax, dword [?_5516]
    test eax, eax
    jge ?_0667
    push ?_5143
    push 378
    push ?_5141
    call ?_0258
    add esp, 12
?_0667: pop edi
    pop esi
    ret
    nop
    nop
    nop
    nop
?_0668: push ebp
    mov ebp, esp
    mov eax, dword [ebp+8H]
    push ebx
    mov dword [?_5515], eax
    push esi
    shl eax, 4
    push edi
    mov edi, eax
    xor esi, esi
    push edi
    mov dword [?_5516], esi
    mov dword [?_5518], esi
    mov dword [?_5517], esi
    mov dword [?_5519], esi
    call ?_3109
    add esp, 4
    mov dword [?_5522], eax
    mov dword [ebp+8H], edi
    mov edi, dword [?_5522]
    mov ebx, dword [ebp+8H]
    xor eax, eax
    lea ecx, [edi+edi*2]
    and ecx, 03H
    sub ebx, ecx
    jle ?_0669
    rep stosb
    mov ecx, ebx
    and ebx, 03H
    shr ecx, 2
    rep stosd
?_0669: add ecx, ebx
    rep stosb
    mov eax, dword [?_5145]
    mov ecx, dword [?_5146]
    mov dword [?_5782], esi
    mov dword [?_5781], esi
    mov dword [?_5784], esi
    mov dword [?_5783], esi
    mov dword [?_5785], esi
    mov dword [?_5786], esi
    pop edi
    pop esi
    mov dword [?_5779], eax
    mov dword [?_5780], ecx
    pop ebx
    pop ebp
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
    nop
    nop
?_0670: mov eax, dword [?_5516]
    mov ecx, dword [?_5517]
    sub esp, 1040
    test eax, eax
    jnz ?_0671
    test ecx, ecx
    jnz ?_0671
    mov eax, dword [?_5518]
    mov edx, dword [?_5519]
    mov ecx, eax
    sar ecx, 10
    push ecx
    push eax
    push edx
    lea eax, [esp+1CH]
    push ?_5154
    push eax
    call ?_3039
    add esp, 20
    jmp ?_0672
?_0671: mov edx, eax
    sar edx, 10
    push edx
    mov edx, dword [?_5519]
    push eax
    mov eax, dword [?_5518]
    push ecx
    mov ecx, eax
    sar ecx, 10
    push ecx
    push eax
    push edx
    lea eax, [esp+28H]
    push ?_5153
    push eax
    call ?_3039
    add esp, 32
?_0672: push ebp
    lea ecx, [esp+14H]
    push 1
    push ecx
    push 437
    push ?_5141
    call ?_0267
    push 1
    push ?_5152
    push 438
    push ?_5141
    call ?_0267
    mov ebp, ?_5779
    add esp, 32
    mov edx, ebp
    test edx, edx
    je ?_0685
    push ebx
    push esi
    push edi
?_0673: mov esi, dword [esp+424H]
    test esi, esi
    jz ?_0674
    push esi
    push ebp
    call ?_3222
    add esp, 8
    test eax, eax
    jz ?_0674
    mov bl, 1
    jmp ?_0675
?_0674: xor bl, bl
?_0675: mov eax, dword [ebp+1CH]
    test eax, eax
    jle ?_0684
    cmp byte [ebp], 33
    jnz ?_0676
    mov eax, dword [ebp+14H]
    test eax, eax
    jnz ?_0676
    test bl, bl
    je ?_0684
?_0676: test esi, esi
    jz ?_0677
    test bl, bl
    je ?_0684
?_0677: mov edi, ebp
    or ecx, 0FFFFFFFFH
    xor eax, eax
    lea edx, [esp+10H]
    repne scasb
    not ecx
    sub edi, ecx
    push 58
    mov eax, ecx
    mov esi, edi
    mov edi, edx
    shr ecx, 2
    rep movsd
    mov ecx, eax
    and ecx, 03H
    rep movsb
    lea ecx, [esp+14H]
    push ecx
    call ?_3073
    add esp, 8
    test eax, eax
    jz ?_0678
    mov byte [eax], 0
?_0678: mov eax, dword [ebp+10H]
    test eax, eax
    jnz ?_0679
    mov ecx, dword [ebp+14H]
    test ecx, ecx
    jnz ?_0679
    mov edx, dword [ebp+20H]
    mov eax, dword [ebp+18H]
    mov ecx, dword [ebp+1CH]
    push edx
    mov edx, eax
    push ecx
    sar edx, 10
    push edx
    push eax
    lea eax, [esp+20H]
    lea ecx, [esp+30H]
    push eax
    push ?_5151
    push ecx
    call ?_3039
    add esp, 28
    jmp ?_0680
?_0679: mov edx, dword [ebp+20H]
    mov ecx, dword [ebp+18H]
    push edx
    mov edx, dword [ebp+1CH]
    push edx
    mov edx, dword [ebp+14H]
    push edx
    mov edx, ecx
    sar edx, 10
    push edx
    mov edx, eax
    sar edx, 10
    push edx
    push ecx
    push eax
    lea eax, [esp+2CH]
    push eax
    lea ecx, [esp+40H]
    push ?_5150
    push ecx
    call ?_3039
    add esp, 40
?_0680: lea edx, [esp+20H]
    push 1
    push edx
    push 460
    push ?_5141
    call ?_0267
    add esp, 16
    test bl, bl
    jz ?_0684
    mov eax, dword [?_5515]
    mov esi, dword [?_5522]
    xor edi, edi
    test eax, eax
    jle ?_0683
?_0681: mov eax, dword [esi+8H]
    test eax, eax
    jz ?_0682
    cmp dword [esi], ebp
    jnz ?_0682
    mov eax, dword [esi+0CH]
    mov edx, dword [esi+4H]
    mov ecx, eax
    sar ecx, 10
    push ecx
    push eax
    push edx
    lea eax, [esp+2CH]
    push ?_5149
    push eax
    call ?_3039
    lea ecx, [esp+34H]
    push 1
    push ecx
    push 469
    push ?_5141
    call ?_0267
    add esp, 36
?_0682: mov eax, dword [?_5515]
    inc edi
    add esi, 16
    cmp edi, eax
    jl ?_0681
?_0683: push 1
    push ?_5148
    push 472
    push ?_5141
    call ?_0267
    add esp, 16
?_0684: mov ebp, dword [ebp+24H]
    test ebp, ebp
    jne ?_0673
    pop edi
    pop esi
    pop ebx
?_0685: push 1
    push ?_5147
    push 476
    push ?_5141
    call ?_0267
    add esp, 16
    pop ebp
    add esp, 1040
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
?_0686: mov eax, dword [?_5517]
    mov ecx, dword [?_5516]
    sub esp, 1024
    push ebx
    xor ebx, ebx
    push esi
    cmp eax, ebx
    push edi
    jnz ?_0687
    cmp ecx, ebx
    jnz ?_0687
    cmp dword [?_5521], ebx
    je ?_0692
    jmp ?_0688
?_0687: push ecx
    mov ecx, dword [?_5519]
    push eax
    mov eax, dword [?_5518]
    push eax
    push ecx
    lea edx, [esp+1CH]
    push ?_5156
    push edx
    call ?_3039
    lea eax, [esp+24H]
    push eax
    call ?_0263
    mov eax, dword [?_5521]
    add esp, 28
    cmp eax, ebx
    jz ?_0689
?_0688: push ebx
    call ?_0670
    add esp, 4
?_0689: mov eax, dword [?_5515]
    xor edi, edi
    cmp eax, ebx
    jle ?_0692
    mov ecx, dword [?_5522]
    lea esi, [ecx+8H]
?_0690: cmp dword [esi], ebx
    jz ?_0691
    mov edx, dword [esi-4H]
    lea eax, [esp+0CH]
    push edx
    push ?_5155
    push eax
    call ?_3039
    lea ecx, [esp+18H]
    push 1
    push ecx
    push 515
    push ?_5141
    call ?_0267
    mov edx, dword [esi]
    push edx
    call ?_3158
    add esp, 32
    mov dword [esi], ebx
?_0691: mov eax, dword [?_5515]
    inc edi
    add esi, 16
    cmp edi, eax
    jl ?_0690
?_0692: mov eax, dword [?_5786]
    mov dword [?_5519], ebx
    cmp eax, ebx
    mov dword [?_5517], ebx
    mov dword [?_5518], ebx
    mov dword [?_5516], ebx
    mov dword [?_5515], ebx
    jz ?_0694
?_0693: mov esi, dword [eax+24H]
    push eax
    call ?_3158
    add esp, 4
    cmp esi, ebx
    mov eax, esi
    jnz ?_0693
?_0694: mov eax, dword [?_5522]
    push eax
    call ?_3158
    add esp, 4
    mov dword [?_5522], ebx
    pop edi
    pop esi
    pop ebx
    add esp, 1024
    ret
    nop
    nop
    nop
    nop
    nop
?_0695: push ebp
    mov ebp, esp
    push ebx
    mov ebx, dword [ebp+8H]
    push esi
    push edi
    test ebx, ebx
    je ?_0703
    mov eax, dword [ebp+0CH]
    test eax, eax
    jbe ?_0703
    mov edi, dword [ebp+10H]
    test edi, edi
    jle ?_0703
    lea esi, [eax+4H]
    and eax, 03H
    jle ?_0696
    mov ecx, 4
    sub ecx, eax
    add esi, ecx
?_0696: mov eax, dword [ebx]
    test eax, eax
    jnz ?_0697
    mov edx, esi
    push ?_5158
    imul edx, edi
    add edx, 16
    push edx
    call ?_0640
    mov dword [ebx], eax
    add esp, 8
    mov dword [eax], 0
    mov dword [eax+4H], edi
    mov dword [eax+8H], esi
    mov dword [eax+0CH], 0
    jmp ?_0701
?_0697: mov ecx, dword [eax]
    mov edx, dword [eax+4H]
    cmp ecx, edx
    jge ?_0698
    cmp dword [eax+8H], esi
    jz ?_0699
?_0698: mov eax, dword [eax+0CH]
    test eax, eax
    jnz ?_0697
    jmp ?_0700
?_0699: test eax, eax
    jnz ?_0701
?_0700: mov edx, esi
    push ?_5157
    imul edx, edi
    add edx, 16
    push edx
    call ?_0640
    mov dword [eax], 0
    mov dword [eax+4H], edi
    mov dword [eax+8H], esi
    mov ecx, dword [ebx]
    mov dword [eax+0CH], ecx
    add esp, 8
    mov dword [ebx], eax
?_0701: mov edi, dword [eax+4H]
    xor ecx, ecx
    test edi, edi
    lea edx, [eax+10H]
    jle ?_0703
?_0702: cmp dword [edx], 0
    jz ?_0704
    mov ebx, dword [eax+8H]
    inc ecx
    add edx, ebx
    cmp ecx, edi
    jl ?_0702
?_0703: pop edi
    pop esi
    xor eax, eax
    pop ebx
    pop ebp
    ret
