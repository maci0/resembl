; ---- 10002770 ----
?_0162:
    sub esp, 640
    mov eax, dword [esp+284H]
    push ebp
    push esi
    push 0
    mov ecx, dword [eax+4H]
    mov byte [esp+16H], 0
    mov dword [esp+28H], ecx
    call near [imp_SetUnhandledExceptionFilter]
    lea edx, [esp+188H]
    push 256
    push edx
    push 0
    call near [imp_GetModuleFileNameA]
    test eax, eax
    je ?_0212
    mov cl, byte [esp+188H]
    lea eax, [esp+188H]
    test cl, cl
    jz ?_0164
?_0163: mov cl, byte [eax+1H]
    inc eax
    test cl, cl
    jnz ?_0163
    lea ecx, [esp+188H]
    cmp eax, ecx
    jc ?_0165
?_0164: cmp byte [eax], 46
    jz ?_0166
    dec eax
    lea edx, [esp+188H]
    cmp eax, edx
    jnc ?_0164
?_0165: cmp byte [eax], 46
    jnz ?_0167
?_0166: inc eax
    mov byte [eax], 100
    inc eax
    mov byte [eax], 98
    inc eax
    mov byte [eax], 103
    mov byte [eax+1H], 0
?_0167: mov esi, dword [imp_CreateFileA]
    push 0
    push 128
    push 3
    push 0
    push 1
    lea eax, [esp+19CH]
    push -2147483648
    push eax
    call esi
    mov ebp, eax
    cmp ebp, -1
    mov dword [esp+28H], ebp
    je ?_0211
    push ebx
    push edi
    mov edi, dword [imp_ReadFile]
    lea ecx, [esp+20H]
    push 0
    push ecx
    lea edx, [esp+24H]
    push 4
    push edx
    push ebp
    call edi
    cmp dword [esp+20H], 4
    jne ?_0209
    mov eax, dword [esp+1CH]
    push 4
    push 4096
    push eax
    push 0
    call near [imp_VirtualAlloc]
    mov ebx, eax
    test ebx, ebx
    mov dword [esp+34H], ebx
    je ?_0208
    mov edx, dword [esp+1CH]
    lea ecx, [esp+20H]
    push 0
    push ecx
    push edx
    push ebx
    push ebp
    call edi
    mov eax, dword [esp+1CH]
    mov ecx, dword [esp+20H]
    cmp eax, ecx
    jne ?_0207
    push 0
    push 128
    push 4
    push 0
    push 0
    push 1073741824
    push ?_5096
    call esi
    mov ebp, eax
    mov eax, dword [ebx]
    mov edx, dword [esp+20H]
    lea ecx, [ebx+10H]
    shr edx, 2
    sub edx, 4
    mov dword [esp+1CH], 0
    jz ?_0169
?_0168: mov edx, eax
    add ecx, 4
    shr edx, 17
    shl eax, 15
    or eax, edx
    mov edx, dword [ecx-4H]
    xor edx, eax
    mov dword [ecx-4H], edx
    mov esi, dword [esp+20H]
    mov edx, dword [esp+1CH]
    shr esi, 2
    inc edx
    sub esi, 4
    cmp edx, esi
    mov dword [esp+1CH], edx
    jc ?_0168
?_0169: cmp ebp, -1
    je ?_0206
    call near [imp_GetCurrentProcess]
    mov cx, word [?_5094]
    mov esi, ?_5093
    mov word [esp+14H], cx
    mov ecx, 6
    lea edi, [esp+74H]
    mov dl, byte [?_5095]
    rep movsd
    movsw
    mov dword [esp+38H], eax
    mov eax, dword [esp+2CH]
    push 2
    push 0
    mov ebx, dword [eax+0C4H]
    push -1
    push ebp
    mov dword [esp+38H], 2048
    mov byte [esp+26H], dl
    mov byte [esp+2BH], 32
    movsb
    call near [imp_SetFilePointer]
    mov esi, dword [imp_WriteFile]
    lea eax, [esp+10H]
    push 0
    push eax
    lea ecx, [esp+7CH]
    push 26
    push ecx
    push ebp
    call esi
    lea edx, [esp+90H]
    push 256
    push edx
    push 0
    push 0
    push 2
    push 1024
    call near [imp_GetDateFormatA]
    test eax, eax
    jz ?_0170
    lea ecx, [esp+10H]
    push 0
    dec eax
    push ecx
    lea edx, [esp+98H]
    push eax
    push edx
    push ebp
    call esi
    lea eax, [esp+10H]
    push 0
    push eax
    lea ecx, [esp+23H]
    push 1
    push ecx
    push ebp
    call esi
?_0170: lea edx, [esp+90H]
    push 256
    push edx
    push 0
    push 0
    push 8
    push 1024
    call near [imp_GetTimeFormatA]
    test eax, eax
    jz ?_0171
    lea ecx, [esp+10H]
    push 0
    dec eax
    push ecx
    lea edx, [esp+98H]
    push eax
    push edx
    push ebp
    call esi
    lea eax, [esp+10H]
    push 0
    push eax
    lea ecx, [esp+1CH]
    push 2
    push ecx
    push ebp
    call esi
?_0171: mov edi, dword [esp+294H]
    mov edx, dword [edi]
    mov eax, dword [edx]
    cmp eax, 3221225614
    ja ?_0185
    je ?_0183
    cmp eax, 3221225501
    ja ?_0178
    je ?_0177
    cmp eax, 3221225477
    ja ?_0176
    jz ?_0173
    cmp eax, 2147483651
    jz ?_0172
    cmp eax, 2147483652
    jne ?_0197
    lea eax, [esp+10H]
    push 0
    push eax
    push 11
    push ?_5092
    jmp ?_0184
?_0172: lea eax, [esp+10H]
    push 0
    push eax
    push 10
    push ?_5091
    jmp ?_0184
?_0173: lea eax, [esp+10H]
    push 0
    push eax
    push 17
    push ?_5090
    push ebp
    call esi
    mov ecx, dword [edi]
    push 0
    mov eax, dword [ecx+14H]
    test eax, eax
    jnz ?_0174
    lea edx, [esp+14H]
    push edx
    push 5
    push ?_5089
    jmp ?_0175
?_0174: lea eax, [esp+14H]
    push eax
    push 6
    push ?_5088
?_0175: push ebp
    call esi
    mov ecx, dword [edi]
    lea eax, [esp+90H]
    mov edx, dword [ecx+18H]
    push edx
    push ?_5087
    push eax
    call ?_3039
    add esp, 12
    lea ecx, [esp+10H]
    lea edi, [esp+90H]
    xor eax, eax
    push 0
    push ecx
    or ecx, 0FFFFFFFFH
    lea edx, [esp+98H]
    repne scasb
    not ecx
    dec ecx
    push ecx
    push edx
    jmp ?_0195
?_0176: cmp eax, 3221225478
    jne ?_0197
    lea edx, [esp+10H]
    push 0
    push edx
    push 13
    push ?_5086
    jmp ?_0195
?_0177: lea edx, [esp+10H]
    push 0
    push edx
    push 19
    push ?_5085
    jmp ?_0195
?_0178: add eax, 1073741787
    cmp eax, 104
    ja ?_0197
    xor edx, edx
    mov dl, byte [?_0215+eax]
    jmp near [?_0214+edx*4]
?_0179: lea eax, [esp+10H]
    push 0
    push eax
    push 21
    push ?_5084
    jmp ?_0184
?_0180: lea eax, [esp+10H]
    push 0
    push eax
    push 20
    push ?_5083
    jmp ?_0184
?_0181: lea eax, [esp+10H]
    push 0
    push eax
    push 19
    push ?_5082
    jmp ?_0184
?_0182: lea eax, [esp+10H]
    push 0
    push eax
    push 24
    push ?_5081
    jmp ?_0184
?_0183: lea eax, [esp+10H]
    push 0
    push eax
    push 18
    push ?_5080
?_0184: push ebp
    call esi
    lea ecx, [esp+10H]
    push 0
    push ecx
    lea edx, [esp+1CH]
    push 2
    push edx
    jmp ?_0196
?_0185: add eax, 1073741681
    cmp eax, 110
    ja ?_0197
    xor ecx, ecx
    mov cl, byte [?_0217+eax]
    jmp near [?_0216+ecx*4]
?_0186: lea edx, [esp+10H]
    push 0
    push edx
    push 18
    push ?_5079
    jmp ?_0195
?_0187: lea edx, [esp+10H]
    push 0
    push edx
    push 21
    push ?_5078
    jmp ?_0195
?_0188: lea edx, [esp+10H]
    push 0
    push edx
    push 12
    push ?_5077
    jmp ?_0195
?_0189: lea edx, [esp+10H]
    push 0
    push edx
    push 15
    push ?_5076
    jmp ?_0195
?_0190: lea edx, [esp+10H]
    push 0
    push edx
    push 13
    push ?_5075
    jmp ?_0195
?_0191: lea edx, [esp+10H]
    push 0
    push edx
    push 18
    push ?_5074
    jmp ?_0195
?_0192: lea edx, [esp+10H]
    push 0
    push edx
    push 12
    push ?_5073
    jmp ?_0195
?_0193: lea edx, [esp+10H]
    push 0
    push edx
    push 16
    push ?_5072
    jmp ?_0195
?_0194: lea edx, [esp+10H]
    push 0
    push edx
    push 14
    push ?_5071
?_0195: push ebp
    call esi
    lea eax, [esp+10H]
    push 0
    push eax
    lea ecx, [esp+1CH]
    push 2
    push ecx
?_0196: push ebp
    call esi
?_0197: mov eax, dword [esp+2CH]
    mov edx, dword [esp+34H]
    mov dword [esp+3CH], edx
    mov dword [esp+40H], ebp
    mov ecx, dword [eax+0B8H]
    xor eax, eax
    add ebx, -4
    mov dword [esp+44H], ecx
    mov dword [esp+48H], eax
    mov dword [esp+4CH], eax
    mov dword [esp+50H], eax
    mov dword [esp+54H], eax
    mov dword [esp+24H], ebx
?_0198: mov eax, dword [esp+44H]
    lea edx, [esp+58H]
    push 28
    push edx
    push eax
    call near [imp_VirtualQuery]
    mov ecx, dword [esp+6CH]
    push ecx
    call ?_0233
    add esp, 4
    test al, al
    je ?_0203
    cmp dword [esp+68H], 4096
    jnz ?_0203
    mov edx, dword [esp+2CH]
    mov eax, dword [esp+44H]
    cmp eax, dword [edx+0B8H]
    jz ?_0202
    mov edi, 7
    lea ebx, [esp+90H]
    jmp ?_0200
?_0199: mov eax, dword [esp+44H]
?_0200: push 0
    push edi
    sub eax, edi
    push ebx
    push eax
    mov eax, dword [esp+48H]
    push eax
    call near [imp_ReadProcessMemory]
    test eax, eax
    jnz ?_0201
    dec edi
    inc ebx
    test edi, edi
    jg ?_0199
?_0201: mov edx, dword [esp+44H]
    lea ecx, [esp+48H]
    push ecx
    push edx
    lea eax, [esp+9FH]
    push edi
    push eax
    call ?_0240
    add esp, 16
    test al, al
    seta al
    and al, 01H
    test al, al
    jz ?_0203
?_0202: lea ecx, [esp+3CH]
    push ecx
    call ?_0218
    add esp, 4
    test al, al
    jz ?_0203
    dec dword [esp+28H]
?_0203: mov ecx, dword [esp+24H]
    mov eax, dword [esp+28H]
    add ecx, 4
    test eax, eax
    mov dword [esp+24H], ecx
    jle ?_0204
    push 0
    lea edx, [esp+48H]
    push 4
    mov eax, ecx
    mov ecx, dword [esp+40H]
    push edx
    push eax
    push ecx
    call near [imp_ReadProcessMemory]
    test eax, eax
    jne ?_0198
?_0204: mov eax, dword [?_5511]
    test eax, eax
    jz ?_0205
    push ebp
    call eax
    add esp, 4
    mov byte [esp+1AH], 1
?_0205: lea edx, [esp+10H]
    push 0
    push edx
    lea eax, [esp+1EH]
    push 1
    push eax
    push ebp
    call esi
    push ebp
    call near [imp_CloseHandle]
    push 32768
    push 0
    mov ebx, dword [esp+3CH]
    mov ebp, dword [esp+38H]
    push ebx
    call near [imp_VirtualFree]
    push ebp
    call near [imp_CloseHandle]
    pop edi
    pop ebx
    jmp ?_0212
?_0206: push 1
    push ?_5070
    push 527
    push ?_5069
    call ?_0267
    mov ebp, dword [esp+40H]
    add esp, 16
    push 32768
    push 0
    push ebx
    call near [imp_VirtualFree]
    push ebp
    call near [imp_CloseHandle]
    pop edi
    pop ebx
    jmp ?_0212
?_0207: push 1
    push ?_5068
    push 531
    push ?_5069
    call ?_0267
    add esp, 16
    push 32768
    push 0
    push ebx
    call near [imp_VirtualFree]
    push ebp
    call near [imp_CloseHandle]
    pop edi
    pop ebx
    jmp ?_0212
?_0208: push 1
    push ?_5067
    push 536
    jmp ?_0210
?_0209: push 1
    push ?_5066
    push 539
?_0210: push ?_5069
    call ?_0267
    add esp, 16
    push ebp
    call near [imp_CloseHandle]
    pop edi
    pop ebx
    jmp ?_0212
?_0211: push 1
    push ?_5065
    push 544
    push ?_5069
    call ?_0267
    add esp, 16
?_0212: mov eax, dword [?_5511]
    pop esi
    test eax, eax
    pop ebp
    jz ?_0213
    mov cl, byte [esp+0AH]
    test cl, cl
    jnz ?_0213
    push -1
    call eax
    add esp, 4
?_0213: mov ecx, dword [esp+284H]
    push ecx
    call near [imp_UnhandledExceptionFilter]
    mov eax, 1
    add esp, 640
    ret 4
?_0214:
    dd ?_0182
    dd ?_0181
    dd ?_0179
    dd ?_0180
    dd ?_0197
?_0215: db 00H, 01H, 04H, 04H, 04H, 04H, 04H, 04H
    db 04H, 04H, 04H, 04H, 04H, 04H, 04H, 04H
    db 04H, 04H, 04H, 04H, 04H, 04H, 04H, 04H
    db 04H, 04H, 04H, 04H, 04H, 04H, 04H, 04H
    db 04H, 04H, 04H, 04H, 04H, 04H, 04H, 04H
    db 04H, 04H, 04H, 04H, 04H, 04H, 04H, 04H
    db 04H, 04H, 04H, 04H, 04H, 04H, 04H, 04H
    db 04H, 04H, 04H, 04H, 04H, 04H, 04H, 04H
    db 04H, 04H, 04H, 04H, 04H, 04H, 04H, 04H
    db 04H, 04H, 04H, 04H, 04H, 04H, 04H, 04H
    db 04H, 04H, 04H, 04H, 04H, 04H, 04H, 04H
    db 04H, 04H, 04H, 04H, 04H, 04H, 04H, 04H
    db 04H, 04H, 04H, 04H, 04H, 04H, 04H, 02H
    db 03H, 8DH, 49H, 00H
?_0216:
    dd ?_0186
    dd ?_0187
    dd ?_0188
    dd ?_0189
    dd ?_0190
    dd ?_0191
    dd ?_0192
    dd ?_0193
    dd ?_0194
    dd ?_0197
?_0217: db 00H, 01H, 02H, 03H, 04H, 05H, 06H, 07H
    db 09H, 09H, 09H, 09H, 09H, 09H, 09H, 09H
    db 09H, 09H, 09H, 09H, 09H, 09H, 09H, 09H
    db 09H, 09H, 09H, 09H, 09H, 09H, 09H, 09H
    db 09H, 09H, 09H, 09H, 09H, 09H, 09H, 09H
    db 09H, 09H, 09H, 09H, 09H, 09H, 09H, 09H
    db 09H, 09H, 09H, 09H, 09H, 09H, 09H, 09H
    db 09H, 09H, 09H, 09H, 09H, 09H, 09H, 09H
    db 09H, 09H, 09H, 09H, 09H, 09H, 09H, 09H
    db 09H, 09H, 09H, 09H, 09H, 09H, 09H, 09H
    db 09H, 09H, 09H, 09H, 09H, 09H, 09H, 09H
    db 09H, 09H, 09H, 09H, 09H, 09H, 09H, 09H
    db 09H, 09H, 09H, 09H, 09H, 09H, 09H, 09H
    db 09H, 09H, 09H, 09H, 09H, 09H, 08H, 90H
    db 90H, 90H, 90H, 90H, 90H, 90H, 90H, 90H
    db 90H, 90H, 90H, 90H
?_0218: sub esp, 28
    push ebx
    push ebp
    push esi
    mov esi, dword [esp+2CH]
    push edi
    mov edx, dword [esi]
    mov eax, dword [edx+0CH]
    mov ecx, dword [edx+8H]
    lea edi, [eax+edx+10H]
    xor eax, eax
    test ecx, ecx
    jbe ?_0221
    mov ebx, dword [esi+8H]
?_0219: cmp ebx, dword [edi+4H]
    jc ?_0220
    cmp ebx, dword [edi+8H]
    jbe ?_0222
?_0220: mov ebp, dword [edi]
    inc eax
    cmp eax, ecx
    lea edi, [edi+ebp+10H]
    jc ?_0219
?_0221: pop edi
    pop esi
    pop ebp
    xor al, al
    pop ebx
    add esp, 28
    ret
