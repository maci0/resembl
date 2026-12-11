; ---- 1000AF68 ----
?_1155:
    push ecx
    lea eax, [esp+4H]
    push ?_5160
    push eax
    call ?_3039
    lea ecx, [esp+0CH]
    push 1
    push ecx
    push 1929
    push ?_5209
    call ?_0267
    add esp, 28
    add esp, 256
    ret
?_1156:
    dd ?_1143
    dd ?_1141
    dd ?_1151
    dd ?_1149
    dd ?_1144
    dd ?_1146
    dd ?_1150
    dd ?_1147
    dd ?_1140
    dd ?_1145
    dd ?_1152
    dd ?_1154
    dd ?_1142
    dd ?_1148
    dd ?_1153
    dd ?_1139
    dd ?_1155
?_1157: db 00H, 10H, 10H, 10H, 10H, 10H, 10H, 10H
    db 10H, 10H, 01H, 10H, 10H, 10H, 10H, 10H
    db 10H, 10H, 02H, 10H, 10H, 10H, 10H, 10H
    db 10H, 10H, 10H, 10H, 10H, 10H, 10H, 03H
    db 04H, 10H, 05H, 10H, 06H, 10H, 10H, 10H
    db 10H, 07H, 10H, 10H, 10H, 10H, 08H, 10H
    db 09H, 0AH, 0BH, 10H, 10H, 0CH, 0DH, 10H
    db 0EH, 10H, 10H, 10H, 10H, 10H, 10H, 10H
    db 10H, 10H, 10H, 10H, 10H, 10H, 10H, 10H
    db 10H, 10H, 10H, 10H, 10H, 10H, 10H, 10H
    db 10H, 10H, 10H, 10H, 10H, 10H, 10H, 10H
    db 10H, 0FH, 90H, 90H, 90H, 90H, 90H, 90H
    db 90H, 90H, 90H, 90H
?_1158: push ebp
    mov ebp, esp
    push ecx
    push ebx
    push edi
    mov dword [ebp-4H], 1008
    mov edi, ?_5700
    mov ebx, dword [ebp-4H]
    xor eax, eax
    lea ecx, [edi+edi*2]
    and ecx, 03H
    sub ebx, ecx
    jle ?_1159
    rep stosb
    mov ecx, ebx
    and ebx, 03H
    shr ecx, 2
    rep stosd
?_1159: add ecx, ebx
    rep stosb
    xor ecx, ecx
    pop edi
    mov eax, ?_5701
    or edx, 0FFFFFFFFH
    pop ebx
?_1160: mov byte [eax-4H], cl
    mov dword [eax], edx
    mov dword [eax+10H], edx
    add eax, 24
    inc ecx
    cmp eax, ?_5751
    jl ?_1160
    mov al, 1
    mov byte [?_5707], 2
    mov byte [?_5702], al
    mov byte [?_5706], al
    mov al, 4
    mov byte [?_5708], 3
    mov byte [?_5709], al
    mov byte [?_5710], al
    mov al, 7
    mov byte [?_5711], 5
    mov byte [?_5712], 6
    mov byte [?_5713], al
    mov byte [?_5714], al
    mov byte [?_5715], 8
    mov byte [?_5716], 9
    mov byte [?_5717], 10
    mov byte [?_5718], 11
    mov byte [?_5719], 12
    mov byte [?_5720], 13
    mov byte [?_5721], 14
    mov byte [?_5722], 15
    mov byte [?_5723], 16
    mov byte [?_5724], 17
    mov byte [?_5725], 18
    mov byte [?_5726], 19
    mov byte [?_5727], 20
    mov byte [?_5728], 21
    mov byte [?_5729], 22
    mov byte [?_5730], 23
    mov byte [?_5731], 24
    mov byte [?_5732], 25
    mov byte [?_5733], 26
    mov byte [?_5734], 27
    mov byte [?_5737], 28
    mov byte [?_5738], 29
    mov byte [?_5739], 30
    mov byte [?_5740], 31
    mov byte [?_5741], 32
    mov byte [?_5742], 33
    mov byte [?_5743], 34
    mov byte [?_5745], 35
    mov byte [?_5746], 36
    mov byte [?_5747], 37
    mov byte [?_5748], 38
    mov byte [?_5749], 39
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
?_1161: push ebx
    push esi
    mov esi, dword [esp+0CH]
    mov eax, dword [esi]
    push eax
    call ?_2817
    add esp, 4
    test eax, eax
    jz ?_1163
    mov cl, byte [eax+168H]
    test cl, cl
    jnz ?_1163
    mov dl, byte [esi+4H]
    xor ecx, ecx
    mov eax, ?_5700
?_1162: cmp byte [eax], dl
    jz ?_1164
    add eax, 24
    inc ecx
    cmp eax, ?_5735
    jl ?_1162
?_1163: pop esi
    xor eax, eax
    pop ebx
    ret
