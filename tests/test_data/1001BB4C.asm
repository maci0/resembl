?_3364:
call ?_3177
cmp byte [?_5569], 0
jz ?_3365
jmp ?_4187
?_3365: ret
?_3366: mov eax, dword [esp+4H]
mov ecx, ?_5446
cmp eax, ecx
jc ?_3367
cmp eax, ?_5451
ja ?_3367
sub eax, ecx
sar eax, 5
add eax, 28
push eax
call ?_3610
pop ecx
ret
?_3367: add eax, 32
push eax
call near [imp_EnterCriticalSection]
ret
?_3368: mov eax, dword [esp+4H]
cmp eax, 20
jge ?_3369
add eax, 28
push eax
call ?_3610
pop ecx
ret
?_3369: mov eax, dword [esp+8H]
add eax, 32
push eax
call near [imp_EnterCriticalSection]
ret
?_3370: mov eax, dword [esp+4H]
mov ecx, ?_5446
cmp eax, ecx
jc ?_3371
cmp eax, ?_5451
ja ?_3371
sub eax, ecx
sar eax, 5
add eax, 28
push eax
call ?_3615
pop ecx
ret
?_3371: add eax, 32
push eax
call near [imp_LeaveCriticalSection]
ret
?_3372: mov eax, dword [esp+4H]
cmp eax, 20
jge ?_3373
add eax, 28
push eax
call ?_3615
pop ecx
ret
?_3373: mov eax, dword [esp+8H]
add eax, 32
push eax
call near [imp_LeaveCriticalSection]
ret
?_3374: push esi
mov esi, dword [esp+8H]
cmp esi, dword [?_5811]
jnc ?_3375
mov ecx, esi
mov eax, esi
sar ecx, 5
and eax, 1FH
mov ecx, dword [?_5809+ecx*4]
lea eax, [eax+eax*8]
test byte [ecx+eax*4+4H], 01H
jz ?_3375
push edi
push esi
call ?_4220
push esi
call ?_3376
push esi
mov edi, eax
call ?_4223
add esp, 12
mov eax, edi
pop edi
pop esi
ret
?_3375: call ?_3107
mov dword [eax], 9
call ?_3108
and dword [eax], 00H
or eax, 0FFFFFFFFH
pop esi
ret
?_3376: push esi
mov esi, dword [esp+8H]
push edi
push esi
call ?_4218
cmp eax, -1
pop ecx
jz ?_3379
cmp esi, 1
jz ?_3377
cmp esi, 2
jnz ?_3378
?_3377: push 2
call ?_4218
push 1
mov edi, eax
call ?_4218
pop ecx
cmp eax, edi
pop ecx
jz ?_3379
?_3378: push esi
call ?_4218
pop ecx
push eax
call near [imp_CloseHandle]
test eax, eax
jnz ?_3379
call near [imp_GetLastError]
mov edi, eax
jmp ?_3380
?_3379: xor edi, edi
?_3380: push esi
call ?_4211
mov eax, esi
and esi, 1FH
sar eax, 5
pop ecx
mov eax, dword [?_5809+eax*4]
lea ecx, [esi+esi*8]
and byte [eax+ecx*4+4H], 00H
test edi, edi
jz ?_3381
push edi
call ?_3102
pop ecx
or eax, 0FFFFFFFFH
jmp ?_3382
?_3381: xor eax, eax
?_3382: pop edi
pop esi
ret
?_3383: push esi
mov esi, dword [esp+8H]
mov eax, dword [esi+0CH]
test al, 0FFFFFF83H
jz ?_3384
test al, 08H
jz ?_3384
push dword [esi+8H]
call ?_3158
and word [esi+0CH], 0FBF7H
xor eax, eax
pop ecx
mov dword [esi], eax
mov dword [esi+8H], eax
mov dword [esi+4H], eax
?_3384: pop esi
ret
?_3385: push esi
mov esi, dword [esp+8H]
push dword [esi+10H]
call ?_4224
test eax, eax
pop ecx
jz ?_3390
cmp esi, ?_5448
jnz ?_3386
xor eax, eax
jmp ?_3387
?_3386: cmp esi, ?_5449
jnz ?_3390
push 1
pop eax
?_3387: inc dword [?_5577]
test word [esi+0CH], 10CH
jnz ?_3390
cmp dword [?_5578+eax*4], 0
push ebx
push edi
lea edi, [?_5578+eax*4]
mov ebx, 4096
jnz ?_3388
push ebx
call ?_3109
test eax, eax
pop ecx
mov dword [edi], eax
jnz ?_3388
lea eax, [esi+14H]
push 2
mov dword [esi+8H], eax
mov dword [esi], eax
pop eax
mov dword [esi+18H], eax
mov dword [esi+4H], eax
jmp ?_3389
?_3388: mov edi, dword [edi]
mov dword [esi+18H], ebx
mov dword [esi+8H], edi
mov dword [esi], edi
mov dword [esi+4H], ebx
?_3389:
or word [esi+0CH], 1102H
push 1
pop eax
pop edi
pop ebx
pop esi
ret
?_3390: xor eax, eax
pop esi
ret
?_3391: cmp dword [esp+4H], 0
push esi
jz ?_3392
mov esi, dword [esp+0CH]
test byte [esi+0DH], 10H
jz ?_3392
push esi
call ?_3174
and byte [esi+0DH], 0FFFFFFEEH
and dword [esi+18H], 00H
and dword [esi], 00H
and dword [esi+8H], 00H
pop ecx
?_3392: pop esi
ret
ALIGN 16
?_3393: mov ecx, dword [esp+4H]
test ecx, 3H
jz ?_3395
?_3394: mov al, byte [ecx]
inc ecx
test al, al
jz ?_3396
test ecx, 3H
jnz ?_3394
add eax, 0
?_3395: mov eax, dword [ecx]
mov edx, 2130640639
add edx, eax
xor eax, 0FFFFFFFFH
xor eax, edx
add ecx, 4
test eax, 81010100H
jz ?_3395
mov eax, dword [ecx-4H]
test al, al
jz ?_3399
test ah, ah
jz ?_3398
test eax, 0FF0000H
jz ?_3397
test eax, 0FF000000H
jz ?_3396
jmp ?_3395
?_3396: lea eax, [ecx-1H]
mov ecx, dword [esp+4H]
sub eax, ecx
ret
?_3397: lea eax, [ecx-2H]
mov ecx, dword [esp+4H]
sub eax, ecx
ret
?_3398: lea eax, [ecx-3H]
mov ecx, dword [esp+4H]
sub eax, ecx
ret
?_3399: lea eax, [ecx-4H]
mov ecx, dword [esp+4H]
sub eax, ecx
ret
?_3400: push ebp
mov ebp, esp
push ecx
push ecx
push ebx
push esi
mov esi, dword [?_5584]
push edi
mov edi, dword [ebp+0CH]
xor ebx, ebx
mov dword [ebp-8H], ebx
mov dword [ebp-4H], ebx
mov al, byte [edi]
cmp al, 97
jz ?_3402
cmp al, 114
jz ?_3401
cmp al, 119
jne ?_3417
mov ecx, 769
jmp ?_3403
?_3401: xor ecx, ecx
or esi, 01H
jmp ?_3404
?_3402: mov ecx, 265
?_3403: or esi, 02H
?_3404: push 1
pop edx
?_3405: mov al, byte [edi+1H]
inc edi
cmp al, bl
je ?_3416
cmp edx, ebx
je ?_3416
movsx eax, al
cmp eax, 84
jg ?_3410
jz ?_3409
sub eax, 43
jz ?_3408
sub eax, 25
jz ?_3407
sub eax, 14
jz ?_3406
dec eax
jne ?_3414
cmp dword [ebp-4H], ebx
jne ?_3414
mov dword [ebp-4H], 1
or ecx, 20H
jmp ?_3405
?_3406: cmp dword [ebp-4H], ebx
jne ?_3414
mov dword [ebp-4H], 1
or ecx, 10H
jmp ?_3405
?_3407: test cl, 40H
jnz ?_3414
or ecx, 40H
jmp ?_3405
?_3408: test cl, 02H
jnz ?_3414
and ecx, 0FFFFFFFEH
and esi, 0FFFFFFFCH
or ecx, 02H
or esi, 80H
jmp ?_3405
?_3409: mov eax, 4096
test eax, ecx
jnz ?_3414
or ecx, eax
jmp ?_3405
?_3410: sub eax, 98
jz ?_3413
dec eax
jz ?_3412
sub eax, 11
jz ?_3411
sub eax, 6
jnz ?_3414
test ch, 0FFFFFFC0H
jnz ?_3414
or ch, 40H
jmp ?_3405
?_3411: cmp dword [ebp-8H], ebx
jnz ?_3414
mov dword [ebp-8H], 1
and esi, 0FFFFBFFFH
jmp ?_3405
?_3412: cmp dword [ebp-8H], ebx
jnz ?_3414
mov dword [ebp-8H], 1
or esi, 4000H
jmp ?_3405
?_3413: test ch, 0FFFFFFC0H
jz ?_3415
?_3414: xor edx, edx
jmp ?_3405
?_3415: or ch, 0FFFFFF80H
jmp ?_3405
?_3416: push 420
push dword [ebp+10H]
push ecx
push dword [ebp+8H]
call ?_4226
mov ecx, eax
add esp, 16
cmp ecx, ebx
jge ?_3418
?_3417: xor eax, eax
jmp ?_3419
?_3418: mov eax, dword [ebp+14H]
inc dword [?_5577]
mov dword [eax+0CH], esi
mov dword [eax+4H], ebx
mov dword [eax], ebx
mov dword [eax+8H], ebx
mov dword [eax+1CH], ebx
mov dword [eax+10H], ecx
?_3419: pop edi
pop esi
pop ebx
leave
ret
?_3420: push ebx
push esi
push edi
push 2
xor ebx, ebx
xor edi, edi
call ?_3610
xor esi, esi
cmp dword [?_5814], ebx
pop ecx
jle ?_3426
?_3421: mov eax, dword [?_5812]
mov eax, dword [eax+esi*4]
cmp eax, ebx
jz ?_3424
test byte [eax+0CH], 0FFFFFF83H
jnz ?_3422
push eax
push esi
call ?_3368
pop ecx
pop ecx
mov ecx, dword [?_5812]
mov eax, dword [ecx+esi*4]
test byte [eax+0CH], 0FFFFFF83H
jz ?_3423
push eax
push esi
call ?_3372
pop ecx
pop ecx
?_3422: inc esi
cmp esi, dword [?_5814]
jl ?_3421
jmp ?_3426
?_3423: mov edi, dword [ecx+esi*4]
jmp ?_3425
?_3424: push 56
shl esi, 2
call ?_3109
pop ecx
mov ecx, dword [?_5812]
mov dword [esi+ecx], eax
mov eax, dword [?_5812]
mov eax, dword [esi+eax]
cmp eax, ebx
jz ?_3426
add eax, 32
push eax
call near [imp_InitializeCriticalSection]
mov eax, dword [?_5812]
mov eax, dword [esi+eax]
add eax, 32
push eax
call near [imp_EnterCriticalSection]
mov eax, dword [?_5812]
mov edi, dword [esi+eax]
?_3425: cmp edi, ebx
jz ?_3426
or dword [edi+10H], 0FFFFFFFFH
mov dword [edi+4H], ebx
mov dword [edi+0CH], ebx
mov dword [edi+8H], ebx
mov dword [edi], ebx
mov dword [edi+1CH], ebx
?_3426: push 2
call ?_3615
pop ecx
mov eax, edi
pop edi
pop esi
pop ebx
ret
?_3427: push ebp
mov ebp, esp
push ebx
push esi
mov esi, dword [ebp+0CH]
mov eax, dword [esi+0CH]
mov ebx, dword [esi+10H]
test al, 0FFFFFF82H
je ?_3439
test al, 40H
jne ?_3439
test al, 01H
jz ?_3428
and dword [esi+4H], 00H
test al, 10H
je ?_3439
mov ecx, dword [esi+8H]
and al, 0FFFFFFFEH
mov dword [esi], ecx
mov dword [esi+0CH], eax
?_3428: mov eax, dword [esi+0CH]
and dword [esi+4H], 00H
and dword [ebp+0CH], 00H
and al, 0FFFFFFEFH
or al, 02H
test ax, 10CH
mov dword [esi+0CH], eax
jnz ?_3431
cmp esi, ?_5448
jz ?_3429
cmp esi, ?_5449
jnz ?_3430
?_3429: push ebx
call ?_4224
test eax, eax
pop ecx
jnz ?_3431
?_3430: push esi
call ?_4263
pop ecx
?_3431:
test word [esi+0CH], 108H
push edi
jz ?_3436
mov eax, dword [esi+8H]
mov edi, dword [esi]
sub edi, eax
lea ecx, [eax+1H]
mov dword [esi], ecx
mov ecx, dword [esi+18H]
dec ecx
test edi, edi
mov dword [esi+4H], ecx
jle ?_3432
push edi
push eax
push ebx
call ?_3888
add esp, 12
mov dword [ebp+0CH], eax
jmp ?_3435
?_3432: cmp ebx, -1
jz ?_3433
mov ecx, ebx
mov eax, ebx
sar ecx, 5
and eax, 1FH
mov ecx, dword [?_5809+ecx*4]
lea eax, [eax+eax*8]
lea eax, [ecx+eax*4]
jmp ?_3434
?_3433: mov eax, ?_5455
?_3434: test byte [eax+4H], 20H
jz ?_3435
push 2
push 0
push ebx
call ?_3575
add esp, 12
?_3435: mov eax, dword [esi+8H]
mov cl, byte [ebp+8H]
mov byte [eax], cl
jmp ?_3437
?_3436: push 1
lea eax, [ebp+8H]
pop edi
push edi
push eax
push ebx
call ?_3888
add esp, 12
mov dword [ebp+0CH], eax
?_3437: cmp dword [ebp+0CH], edi
pop edi
jz ?_3438
or dword [esi+0CH], 20H
jmp ?_3440
?_3438: mov eax, dword [ebp+8H]
and eax, 0FFH
jmp ?_3441
?_3439: or al, 20H
mov dword [esi+0CH], eax
?_3440: or eax, 0FFFFFFFFH
?_3441: pop esi
pop ebx
pop ebp
ret
?_3442: push ebp
mov ebp, esp
sub esp, 584
push ebx
push esi
push edi
mov edi, dword [ebp+0CH]
xor esi, esi
mov bl, byte [edi]
inc edi
test bl, bl
mov dword [ebp-0CH], esi
mov dword [ebp-14H], esi
mov dword [ebp+0CH], edi
je ?_3533
mov ecx, dword [ebp-10H]
xor edx, edx
jmp ?_3444
?_3443: mov ecx, dword [ebp-10H]
mov esi, dword [ebp-30H]
xor edx, edx
?_3444: cmp dword [ebp-14H], edx
jl ?_3533
cmp bl, 32
jl ?_3445
cmp bl, 120
jg ?_3445
movsx eax, bl
mov al, byte [?_4954+eax]
and eax, 0FH
jmp ?_3446
?_3445: xor eax, eax
?_3446: movsx eax, byte [?_4956+esi+eax*8]
sar eax, 4
cmp eax, 7
mov dword [ebp-30H], eax
ja ?_3532
jmp near [?_3534+eax*4]
?_3447: or dword [ebp-10H], 0FFFFFFFFH
mov dword [ebp-34H], edx
mov dword [ebp-28H], edx
mov dword [ebp-20H], edx
mov dword [ebp-1CH], edx
mov dword [ebp-4H], edx
mov dword [ebp-24H], edx
jmp ?_3532
?_3448: movsx eax, bl
sub eax, 32
jz ?_3452
sub eax, 3
jz ?_3451
sub eax, 8
jz ?_3450
dec eax
dec eax
jz ?_3449
sub eax, 3
jne ?_3532
or dword [ebp-4H], 08H
jmp ?_3532
?_3449: or dword [ebp-4H], 04H
jmp ?_3532
?_3450: or dword [ebp-4H], 01H
jmp ?_3532
?_3451: or byte [ebp-4H], 0FFFFFF80H
jmp ?_3532
?_3452: or dword [ebp-4H], 02H
jmp ?_3532
?_3453: cmp bl, 42
jnz ?_3455
lea eax, [ebp+10H]
push eax
call ?_3545
test eax, eax
pop ecx
mov dword [ebp-20H], eax
jge ?_3532
or dword [ebp-4H], 04H
neg eax
?_3454: mov dword [ebp-20H], eax
jmp ?_3532
?_3455: mov eax, dword [ebp-20H]
movsx ecx, bl
lea eax, [eax+eax*4]
lea eax, [ecx+eax*2-30H]
jmp ?_3454
?_3456: mov dword [ebp-10H], edx
jmp ?_3532
?_3457: cmp bl, 42
jnz ?_3458
lea eax, [ebp+10H]
push eax
call ?_3545
test eax, eax
pop ecx
mov dword [ebp-10H], eax
jge ?_3532
or dword [ebp-10H], 0FFFFFFFFH
jmp ?_3532
?_3458: lea eax, [ecx+ecx*4]
movsx ecx, bl
lea eax, [ecx+eax*2-30H]
mov dword [ebp-10H], eax
jmp ?_3532
?_3459: cmp bl, 73
jz ?_3462
cmp bl, 104
jz ?_3461
cmp bl, 108
jz ?_3460
cmp bl, 119
jne ?_3532
or byte [ebp-3H], 08H
jmp ?_3532
?_3460: or dword [ebp-4H], 10H
jmp ?_3532
?_3461: or dword [ebp-4H], 20H
jmp ?_3532
?_3462: cmp byte [edi], 54
jnz ?_3463
cmp byte [edi+1H], 52
jnz ?_3463
inc edi
inc edi
or byte [ebp-3H], 0FFFFFF80H
mov dword [ebp+0CH], edi
jmp ?_3532
?_3463: mov dword [ebp-30H], edx
?_3464: mov ecx, dword [?_5475]
mov dword [ebp-24H], edx
movzx eax, bl
test byte [ecx+eax*2+1H], 0FFFFFF80H
jz ?_3465
lea eax, [ebp-14H]
push eax
push dword [ebp+8H]
movsx eax, bl
push eax
call ?_3535
mov bl, byte [edi]
add esp, 12
inc edi
mov dword [ebp+0CH], edi
?_3465: lea eax, [ebp-14H]
push eax
push dword [ebp+8H]
movsx eax, bl
push eax
call ?_3535
add esp, 12
jmp ?_3532
?_3466: movsx eax, bl
cmp eax, 103
jg ?_3487
cmp eax, 101
jge ?_3472
cmp eax, 88
jg ?_3475
je ?_3494
sub eax, 67
je ?_3473
dec eax
dec eax
jz ?_3471
dec eax
dec eax
jz ?_3471
sub eax, 12
jne ?_3522
test word [ebp-4H], 830H
jnz ?_3467
or byte [ebp-3H], 08H
?_3467: mov esi, dword [ebp-10H]
cmp esi, -1
jnz ?_3468
mov esi, 2147483647
?_3468: lea eax, [ebp+10H]
push eax
call ?_3545
test word [ebp-4H], 810H
pop ecx
mov ecx, eax
mov dword [ebp-8H], ecx
je ?_3489
test ecx, ecx
jnz ?_3469
mov ecx, dword [?_5454]
mov dword [ebp-8H], ecx
?_3469: mov dword [ebp-24H], 1
mov eax, ecx
?_3470: mov edx, esi
dec esi
test edx, edx
je ?_3488
cmp word [eax], 0
je ?_3488
inc eax
inc eax
jmp ?_3470
?_3471: mov dword [ebp-34H], 1
add bl, 32
?_3472: or dword [ebp-4H], 40H
lea edi, [ebp-248H]
cmp ecx, edx
mov dword [ebp-8H], edi
jge ?_3481
mov dword [ebp-10H], 6
jmp ?_3482
?_3473:
test word [ebp-4H], 830H
jnz ?_3474
or byte [ebp-3H], 08H
?_3474:
test word [ebp-4H], 810H
lea eax, [ebp+10H]
push eax
jz ?_3476
call ?_3547
push eax
lea eax, [ebp-248H]
push eax
call ?_4266
add esp, 12
mov dword [ebp-0CH], eax
test eax, eax
jge ?_3477
mov dword [ebp-28H], 1
jmp ?_3477
?_3475: sub eax, 90
jz ?_3478
sub eax, 9
jz ?_3474
dec eax
je ?_3500
jmp ?_3522
?_3476: call ?_3545
pop ecx
mov byte [ebp-248H], al
mov dword [ebp-0CH], 1
?_3477: lea eax, [ebp-248H]
mov dword [ebp-8H], eax
jmp ?_3522
?_3478: lea eax, [ebp+10H]
push eax
call ?_3545
test eax, eax
pop ecx
jz ?_3480
mov ecx, dword [eax+4H]
test ecx, ecx
jz ?_3480
test byte [ebp-3H], 08H
jz ?_3479
movsx eax, word [eax]
shr eax, 1
mov dword [ebp-8H], ecx
mov dword [ebp-0CH], eax
mov dword [ebp-24H], 1
jmp ?_3522
?_3479: and dword [ebp-24H], 00H
mov dword [ebp-8H], ecx
movsx eax, word [eax]
jmp ?_3521
?_3480: mov eax, dword [?_5453]
mov dword [ebp-8H], eax
push eax
jmp ?_3486
?_3481: jnz ?_3482
cmp bl, 103
jnz ?_3482
mov dword [ebp-10H], 1
?_3482: mov eax, dword [ebp+10H]
push dword [ebp-34H]
add eax, 8
mov dword [ebp+10H], eax
push dword [ebp-10H]
mov ecx, dword [eax-8H]
mov dword [ebp-48H], ecx
mov eax, dword [eax-4H]
mov dword [ebp-44H], eax
movsx eax, bl
push eax
lea eax, [ebp-248H]
push eax
lea eax, [ebp-48H]
push eax
call near [?_5469]
mov esi, dword [ebp-4H]
add esp, 20
and esi, 80H
jz ?_3483
cmp dword [ebp-10H], 0
jnz ?_3483
lea eax, [ebp-248H]
push eax
call near [?_5472]
pop ecx
?_3483: cmp bl, 103
jnz ?_3484
test esi, esi
jnz ?_3484
lea eax, [ebp-248H]
push eax
call near [?_5470]
pop ecx
?_3484: cmp byte [ebp-248H], 45
jnz ?_3485
or byte [ebp-3H], 01H
lea edi, [ebp-247H]
mov dword [ebp-8H], edi
?_3485: push edi
?_3486: call ?_3393
pop ecx
jmp ?_3521
?_3487: sub eax, 105
je ?_3500
sub eax, 5
je ?_3497
dec eax
je ?_3496
dec eax
jz ?_3493
sub eax, 3
je ?_3467
dec eax
dec eax
je ?_3501
sub eax, 3
jne ?_3522
mov dword [ebp-2CH], 39
jmp ?_3495
?_3488: sub eax, ecx
sar eax, 1
jmp ?_3521
?_3489: test ecx, ecx
jnz ?_3490
mov ecx, dword [?_5453]
mov dword [ebp-8H], ecx
?_3490: mov eax, ecx
?_3491: mov edx, esi
dec esi
test edx, edx
jz ?_3492
cmp byte [eax], 0
jz ?_3492
inc eax
jmp ?_3491
?_3492: sub eax, ecx
jmp ?_3521
?_3493: mov dword [ebp-10H], 8
?_3494: mov dword [ebp-2CH], 7
?_3495: test byte [ebp-4H], 0FFFFFF80H
mov dword [ebp-0CH], 16
jz ?_3502
mov al, byte [ebp-2CH]
mov byte [ebp-16H], 48
add al, 81
mov dword [ebp-1CH], 2
mov byte [ebp-15H], al
jmp ?_3502
?_3496: test byte [ebp-4H], 0FFFFFF80H
mov dword [ebp-0CH], 8
jz ?_3502
or byte [ebp-3H], 02H
jmp ?_3502
?_3497: lea eax, [ebp+10H]
push eax
call ?_3545
test byte [ebp-4H], 20H
pop ecx
jz ?_3498
mov cx, word [ebp-14H]
mov word [eax], cx
jmp ?_3499
?_3498: mov ecx, dword [ebp-14H]
mov dword [eax], ecx
?_3499: mov dword [ebp-28H], 1
jmp ?_3532
?_3500: or dword [ebp-4H], 40H
?_3501: mov dword [ebp-0CH], 10
?_3502: test byte [ebp-3H], 0FFFFFF80H
jz ?_3503
lea eax, [ebp+10H]
push eax
call ?_3546
pop ecx
jmp ?_3508
?_3503: test byte [ebp-4H], 20H
jz ?_3506
test byte [ebp-4H], 40H
lea eax, [ebp+10H]
push eax
jz ?_3505
call ?_3545
pop ecx
movsx eax, ax
?_3504: cdq
jmp ?_3508
?_3505: call ?_3545
pop ecx
movzx eax, ax
jmp ?_3504
?_3506: test byte [ebp-4H], 40H
lea eax, [ebp+10H]
push eax
jz ?_3507
call ?_3545
pop ecx
jmp ?_3504
?_3507: call ?_3545
pop ecx
xor edx, edx
?_3508: test byte [ebp-4H], 40H
jz ?_3510
test edx, edx
jg ?_3510
jl ?_3509
test eax, eax
jnc ?_3510
?_3509: neg eax
adc edx, 0
mov esi, eax
neg edx
or byte [ebp-3H], 01H
mov edi, edx
jmp ?_3511
?_3510: mov esi, eax
mov edi, edx
?_3511: test byte [ebp-3H], 0FFFFFF80H
jnz ?_3512
and edi, 00H
?_3512: cmp dword [ebp-10H], 0
jge ?_3513
mov dword [ebp-10H], 1
jmp ?_3514
?_3513: and dword [ebp-4H], 0FFFFFFF7H
?_3514: mov eax, esi
or eax, edi
jnz ?_3515
and dword [ebp-1CH], 00H
?_3515: lea eax, [ebp-49H]
mov dword [ebp-8H], eax
?_3516: mov eax, dword [ebp-10H]
dec dword [ebp-10H]
test eax, eax
jg ?_3517
mov eax, esi
or eax, edi
jz ?_3519
?_3517: mov eax, dword [ebp-0CH]
cdq
push edx
push eax
push edi
push esi
mov dword [ebp-40H], eax
mov dword [ebp-3CH], edx
call ?_4281
push dword [ebp-3CH]
mov ebx, eax
add ebx, 48
push dword [ebp-40H]
push edi
push esi
call ?_4275
cmp ebx, 57
mov esi, eax
mov edi, edx
jle ?_3518
add ebx, dword [ebp-2CH]
?_3518: mov eax, dword [ebp-8H]
dec dword [ebp-8H]
mov byte [eax], bl
jmp ?_3516
?_3519: lea eax, [ebp-49H]
sub eax, dword [ebp-8H]
inc dword [ebp-8H]
test byte [ebp-3H], 02H
mov dword [ebp-0CH], eax
jz ?_3522
mov ecx, dword [ebp-8H]
cmp byte [ecx], 48
jnz ?_3520
test eax, eax
jnz ?_3522
?_3520: dec dword [ebp-8H]
inc eax
mov ecx, dword [ebp-8H]
mov byte [ecx], 48
?_3521: mov dword [ebp-0CH], eax
?_3522: cmp dword [ebp-28H], 0
jne ?_3532
mov ebx, dword [ebp-4H]
test bl, 40H
jz ?_3526
test bh, 01H
jz ?_3523
mov byte [ebp-16H], 45
jmp ?_3525
?_3523: test bl, 01H
jz ?_3524
mov byte [ebp-16H], 43
jmp ?_3525
?_3524: test bl, 02H
jz ?_3526
mov byte [ebp-16H], 32
?_3525: mov dword [ebp-1CH], 1
?_3526: mov esi, dword [ebp-20H]
sub esi, dword [ebp-1CH]
sub esi, dword [ebp-0CH]
test bl, 0CH
jnz ?_3527
lea eax, [ebp-14H]
push eax
push dword [ebp+8H]
push esi
push 32
call ?_3539
add esp, 16
?_3527: lea eax, [ebp-14H]
push eax
lea eax, [ebp-16H]
push dword [ebp+8H]
push dword [ebp-1CH]
push eax
call ?_3542
add esp, 16
test bl, 08H
jz ?_3528
test bl, 04H
jnz ?_3528
lea eax, [ebp-14H]
push eax
push dword [ebp+8H]
push esi
push 48
call ?_3539
add esp, 16
?_3528: cmp dword [ebp-24H], 0
jz ?_3530
cmp dword [ebp-0CH], 0
jle ?_3530
mov eax, dword [ebp-0CH]
mov ebx, dword [ebp-8H]
lea edi, [eax-1H]
?_3529: mov ax, word [ebx]
inc ebx
push eax
lea eax, [ebp-38H]
push eax
inc ebx
call ?_4266
pop ecx
test eax, eax
pop ecx
jle ?_3531
lea ecx, [ebp-14H]
push ecx
push dword [ebp+8H]
push eax
lea eax, [ebp-38H]
push eax
call ?_3542
add esp, 16
mov eax, edi
dec edi
test eax, eax
jnz ?_3529
jmp ?_3531
?_3530: lea eax, [ebp-14H]
push eax
push dword [ebp+8H]
push dword [ebp-0CH]
push dword [ebp-8H]
call ?_3542
add esp, 16
?_3531: test byte [ebp-4H], 04H
jz ?_3532
lea eax, [ebp-14H]
push eax
push dword [ebp+8H]
push esi
push 32
call ?_3539
add esp, 16
?_3532: mov edi, dword [ebp+0CH]
mov bl, byte [edi]
inc edi
test bl, bl
mov dword [ebp+0CH], edi
jne ?_3443
?_3533: mov eax, dword [ebp-14H]
pop edi
pop esi
pop ebx
leave
ret
?_3534:
dd ?_3464
dd ?_3447
dd ?_3448
dd ?_3453
dd ?_3456
dd ?_3457
dd ?_3459
dd ?_3466
?_3535: push ebp
mov ebp, esp
mov ecx, dword [ebp+0CH]
dec dword [ecx+4H]
js ?_3536
mov edx, dword [ecx]
mov al, byte [ebp+8H]
mov byte [edx], al
inc dword [ecx]
movzx eax, al
jmp ?_3537
?_3536: push ecx
push dword [ebp+8H]
call ?_3427
pop ecx
pop ecx
?_3537: cmp eax, -1
mov eax, dword [ebp+10H]
jnz ?_3538
or dword [eax], 0FFFFFFFFH
pop ebp
ret
?_3538: inc dword [eax]
pop ebp
ret
?_3539: push esi
push edi
mov edi, dword [esp+10H]
mov eax, edi
dec edi
test eax, eax
jle ?_3541
mov esi, dword [esp+18H]
?_3540: push esi
push dword [esp+18H]
push dword [esp+14H]
call ?_3535
add esp, 12
cmp dword [esi], -1
jz ?_3541
mov eax, edi
dec edi
test eax, eax
jg ?_3540
?_3541: pop edi
pop esi
ret
?_3542: push ebx
mov ebx, dword [esp+0CH]
mov eax, ebx
dec ebx
push esi
push edi
test eax, eax
jle ?_3544
mov edi, dword [esp+1CH]
mov esi, dword [esp+10H]
?_3543: movsx eax, byte [esi]
push edi
inc esi
push dword [esp+1CH]
push eax
call ?_3535
add esp, 12
cmp dword [edi], -1
jz ?_3544
mov eax, ebx
dec ebx
test eax, eax
jg ?_3543
?_3544: pop edi
pop esi
pop ebx
ret
?_3545: mov eax, dword [esp+4H]
add dword [eax], 4
mov eax, dword [eax]
mov eax, dword [eax-4H]
ret
?_3546: mov eax, dword [esp+4H]
add dword [eax], 8
mov ecx, dword [eax]
mov eax, dword [ecx-8H]
mov edx, dword [ecx-4H]
ret
?_3547: mov eax, dword [esp+4H]
add dword [eax], 4
mov eax, dword [eax]
mov ax, word [eax-4H]
ret
?_3548: push ebp
mov ebp, esp
sub esp, 72
push ebx
push esi
push edi
push 1152
call ?_3109
mov esi, eax
pop ecx
test esi, esi
jnz ?_3549
push 27
call ?_3352
pop ecx
?_3549: mov dword [?_5809], esi
mov dword [?_5811], 32
lea eax, [esi+480H]
?_3550: cmp esi, eax
jnc ?_3551
and byte [esi+4H], 00H
or dword [esi], 0FFFFFFFFH
and dword [esi+8H], 00H
mov byte [esi+5H], 10
mov eax, dword [?_5809]
add esi, 36
add eax, 1152
jmp ?_3550
?_3551: lea eax, [ebp-48H]
push eax
call near [imp_GetStartupInfoA]
cmp word [ebp-16H], 0
je ?_3561
mov eax, dword [ebp-14H]
test eax, eax
je ?_3561
mov edi, dword [eax]
lea ebx, [eax+4H]
lea eax, [ebx+edi]
mov dword [ebp-4H], eax
mov eax, 2048
cmp edi, eax
jl ?_3552
mov edi, eax
?_3552: cmp dword [?_5811], edi
jge ?_3557
mov esi, ?_5810
?_3553: push 1152
call ?_3109
test eax, eax
pop ecx
jz ?_3556
add dword [?_5811], 32
mov dword [esi], eax
lea ecx, [eax+480H]
?_3554: cmp eax, ecx
jnc ?_3555
and byte [eax+4H], 00H
or dword [eax], 0FFFFFFFFH
and dword [eax+8H], 00H
mov byte [eax+5H], 10
mov ecx, dword [esi]
add eax, 36
add ecx, 1152
jmp ?_3554
?_3555: add esi, 4
cmp dword [?_5811], edi
jl ?_3553
jmp ?_3557
?_3556: mov edi, dword [?_5811]
?_3557: xor esi, esi
test edi, edi
jle ?_3561
?_3558: mov eax, dword [ebp-4H]
mov ecx, dword [eax]
cmp ecx, -1
jz ?_3560
mov al, byte [ebx]
test al, 01H
jz ?_3560
test al, 08H
jnz ?_3559
push ecx
call near [imp_GetFileType]
test eax, eax
jz ?_3560
?_3559: mov ecx, esi
mov eax, esi
sar ecx, 5
and eax, 1FH
mov ecx, dword [?_5809+ecx*4]
lea eax, [eax+eax*8]
lea eax, [ecx+eax*4]
mov ecx, dword [ebp-4H]
mov ecx, dword [ecx]
mov dword [eax], ecx
mov cl, byte [ebx]
mov byte [eax+4H], cl
?_3560: add dword [ebp-4H], 4
inc esi
inc ebx
cmp esi, edi
jl ?_3558
?_3561: xor ebx, ebx
?_3562: mov ecx, dword [?_5809]
lea eax, [ebx+ebx*8]
cmp dword [ecx+eax*4], -1
lea esi, [ecx+eax*4]
jnz ?_3567
test ebx, ebx
mov byte [esi+4H], -127
jnz ?_3563
push -10
pop eax
jmp ?_3564
?_3563: mov eax, ebx
dec eax
neg eax
sbb eax, eax
add eax, -11
?_3564: push eax
call near [imp_GetStdHandle]
mov edi, eax
cmp edi, -1
jz ?_3565
push edi
call near [imp_GetFileType]
test eax, eax
jz ?_3565
and eax, 0FFH
mov dword [esi], edi
cmp eax, 2
jnz ?_3566
?_3565: or byte [esi+4H], 40H
jmp ?_3568
?_3566: cmp eax, 3
jnz ?_3568
or byte [esi+4H], 08H
jmp ?_3568
?_3567: or byte [esi+4H], 0FFFFFF80H
?_3568: inc ebx
cmp ebx, 3
jl ?_3562
push dword [?_5811]
call near [imp_SetHandleCount]
pop edi
pop esi
pop ebx
leave
ret
?_3569: push ebx
push esi
push edi
mov esi, ?_5809
?_3570: mov eax, dword [esi]
test eax, eax
jz ?_3574
mov edi, eax
add eax, 1152
cmp edi, eax
jnc ?_3573
lea ebx, [edi+0CH]
?_3571: cmp dword [ebx-4H], 0
jz ?_3572
push ebx
call near [imp_DeleteCriticalSection]
?_3572: mov eax, dword [esi]
add edi, 36
add eax, 1152
add ebx, 36
cmp edi, eax
jc ?_3571
?_3573: push dword [esi]
call ?_3158
and dword [esi], 00H
pop ecx
?_3574: add esi, 4
cmp esi, ?_5811
jl ?_3570
pop edi
pop esi
pop ebx
ret
?_3575: push esi
mov esi, dword [esp+8H]
cmp esi, dword [?_5811]
jnc ?_3576
mov ecx, esi
mov eax, esi
sar ecx, 5
and eax, 1FH
mov ecx, dword [?_5809+ecx*4]
lea eax, [eax+eax*8]
test byte [ecx+eax*4+4H], 01H
jz ?_3576
push edi
push esi
call ?_4220
push dword [esp+18H]
push dword [esp+18H]
push esi
call ?_3577
push esi
mov edi, eax
call ?_4223
add esp, 20
mov eax, edi
pop edi
pop esi
ret
?_3576: call ?_3107
mov dword [eax], 9
call ?_3108
and dword [eax], 00H
or eax, 0FFFFFFFFH
pop esi
ret
